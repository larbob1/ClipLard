import hashlib
import json
from dataclasses import replace
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.media_slots import list_slots,ResourceDeferred
from cliplard.resources import Resources,GIB
from cliplard.storage import database,register_candidate
from cliplard.thumbnail_preview import ThumbnailCache,_png,_frame,RGB_BYTES,WIDTH,HEIGHT,MAX_ENTRIES
from cliplard.transcription import Transcript,Segment


class ThumbnailTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.tool=root/"tool.exe"
        self.tool.touch()
        self.clock=lambda:20
        self.now=0
        self.cache=ThumbnailCache(monotonic=lambda:self.now)
        self.sample=Resources(30*GIB,8*GIB,10)
        self.rgb=bytes([255,0,0])*(WIDTH*HEIGHT)
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Thumbnail").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)

    def create(self,conn,at=1000):
        with patch("cliplard.thumbnail_preview.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)), \
             patch("cliplard.thumbnail_preview._frame",return_value=self.rgb) as frame:
            result=self.cache.create(conn,self.cid,self.candidate,at,self.sample,self.tool,self.tool,clock=self.clock)
            self.assertNotEqual(frame.call_args.args[1],self.source)
            self.assertEqual(frame.call_args.args[2],at)
            return result

    def read(self,conn,token):
        return self.cache.read(conn,self.cid,self.candidate,token,clock=self.clock)

    def test_png_dimensions_and_scanlines(self):
        payload=_png(self.rgb)
        self.assertEqual(payload[:8],b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II",payload[16:24]),(WIDTH,HEIGHT))
        offset=8
        chunks={}
        while offset<len(payload):
            size=struct.unpack(">I",payload[offset:offset+4])[0]
            kind=payload[offset+4:offset+8]
            data=payload[offset+8:offset+8+size]
            crc=struct.unpack(">I",payload[offset+8+size:offset+12+size])[0]
            self.assertEqual(crc,zlib.crc32(kind+data)&0xffffffff)
            chunks[kind]=data
            offset+=size+12
        self.assertEqual(zlib.decompress(chunks[b"IDAT"]),
                         (b"\0"+self.rgb[:WIDTH*3])*HEIGHT)
        for bad in (b"",b"x"*(RGB_BYTES+1),bytearray(self.rgb)):
            with self.assertRaises(ValueError):
                _png(bad)

    def test_fixed_frame_arguments(self):
        with patch("cliplard.thumbnail_preview._run",return_value=self.rgb) as run:
            self.assertEqual(_frame(self.tool,self.source,1250),self.rgb)
            args=run.call_args.args[0]
            self.assertEqual(args[args.index("-ss")+1],"1.250")
            self.assertEqual(args[args.index("-frames:v")+1],"1")
            self.assertIn("file",args)
            self.assertEqual(run.call_args.args[2],RGB_BYTES)

    def test_create_read_and_scope(self):
        with database(self.data) as conn:
            result=self.create(conn)
            self.assertNotIn(str(self.source),json.dumps(result))
            self.assertEqual(hashlib.sha256(self.read(conn,result["token"])).hexdigest(),result["sha256"])
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                self.cache.read(conn,other,self.candidate,result["token"],clock=self.clock)
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(self.read(conn,result["token"]),_png(self.rgb))

    def test_expiry_is_not_extended_by_read(self):
        with database(self.data) as conn:
            token=self.create(conn)["token"]
            self.now=119
            self.read(conn,token)
            self.now=120
            with self.assertRaises(ValueError):
                self.read(conn,token)

    def test_revocation_invalidates_existing_preview(self):
        with database(self.data) as conn:
            token=self.create(conn)["token"]
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.read(conn,token)
            self.assertNotIn(token,self.cache._entries)

    def test_tampering_and_review_revision(self):
        with database(self.data) as conn:
            token=self.create(conn)["token"]
            self.cache._entries[token]=replace(self.cache._entries[token],payload=b"bad")
            with self.assertRaises(ValueError):
                self.read(conn,token)
            token=self.create(conn)["token"]
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
            conn.commit()
            self.clock=lambda:22
            with self.assertRaises(ValueError):
                self.read(conn,token)

    def test_bounds_resource_denial_and_lru(self):
        with database(self.data) as conn:
            for at in (999,5000,True):
                with self.assertRaises(ValueError):
                    self.create(conn,at)
            with patch("cliplard.thumbnail_preview._frame") as frame:
                with self.assertRaises(ResourceDeferred):
                    self.cache.create(conn,self.cid,self.candidate,1000,Resources(),
                                      self.tool,self.tool,clock=self.clock)
                frame.assert_not_called()
            tokens=[self.create(conn)["token"] for _ in range(MAX_ENTRIES)]
            self.read(conn,tokens[0])
            extra=self.create(conn)["token"]
            self.assertEqual(len(self.cache._entries),MAX_ENTRIES)
            with self.assertRaises(ValueError):
                self.read(conn,tokens[1])
            self.read(conn,extra)
            self.read(conn,tokens[0])
            self.cache.clear()
            self.assertEqual(len(self.cache._entries),0)
            self.assertEqual(list_slots(conn),[])

    def test_revocation_during_generation_never_caches(self):
        with database(self.data) as conn:
            def revoke(*args):
                with database(self.data) as second:
                    revoke_local_permission(second,self.cid,self.source)
                return self.rgb
            with patch("cliplard.thumbnail_preview.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)), \
                 patch("cliplard.thumbnail_preview._frame",side_effect=revoke):
                with self.assertRaises(ValueError):
                    self.cache.create(conn,self.cid,self.candidate,1000,self.sample,self.tool,self.tool,clock=self.clock)
            self.assertEqual(len(self.cache._entries),0)
            self.assertEqual(list_slots(conn),[])
