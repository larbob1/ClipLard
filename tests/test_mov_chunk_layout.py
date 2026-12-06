import struct
import unittest
from unittest.mock import patch

from cliplard.mov_chunk_layout import review_chunks


def sizes(n,fixed=2,variable=()):
    return struct.pack(">III",0,fixed,n)+b"".join(struct.pack(">I",x) for x in variable)


def mapping(*rows):
    return struct.pack(">II",0,len(rows))+b"".join(struct.pack(">III",*row) for row in rows)


def offsets(*rows,width=4):
    return struct.pack(">II",0,len(rows))+b"".join(struct.pack(">I" if width==4 else ">Q",x) for x in rows)


class ChunkLayoutTests(unittest.TestCase):
    def review(self,sz=None,sc=None,off=None,**kwargs):
        return review_chunks(sizes(6) if sz is None else sz,
            mapping((1,2,1),(3,2,1)) if sc is None else sc,
            offsets(100,110,200) if off is None else off,
            **{"offset_width":4,"source_size":400,"mdat_ranges":((100,150),(200,300)),
               "expected_samples":6,**kwargs})

    def test_fixed_size_and_digest(self):
        r=self.review(expected_fixed_size=2)
        self.assertEqual(r["status"],"matched")
        self.assertEqual((r["checked_chunks"],r["sample_count"],r["covered_bytes"]),(3,6,12))
        self.assertTrue(self.review(expected_fixed_size=2,expected_sha256=r["layout_sha256"])["expected_matched"])
        self.assertEqual(self.review(off=offsets(100,112,200),expected_fixed_size=2,
            expected_sha256=r["layout_sha256"])["reason"],"layout_fingerprint_changed")
        for flag in ("cross_track_layout_checked","data_references_verified","media_bytes_verified",
                     "native_continuity_verified","admission_allowed"):
            self.assertIs(r[flag],False)

    def test_variable_sizes_and_64_bit_offsets(self):
        r=self.review(sz=sizes(6,0,(1,3,5,2,4,1)),off=offsets(100,110,200,width=8),offset_width=8)
        self.assertEqual((r["status"],r["covered_bytes"]),("matched",16))
        self.assertEqual(self.review(sz=sizes(6,0,(1,3,0,2,4,1)))["reason"],"zero_sample_size")
        self.assertEqual(self.review(sz=sizes(6,0,(1,3,5,2,4,1)),
            expected_fixed_size=2)["reason"],"fixed_sample_size_required")

    def test_outside_payload_overlap_and_order(self):
        for positions,reason in (((99,110,200),"chunk_outside_media_data"),
            ((100,148,200),"chunk_outside_media_data"),
            ((100,102,200),"chunk_overlap_or_order"),
            ((110,100,200),"chunk_overlap_or_order"),
            ((100,110,298),"chunk_outside_media_data")):
            self.assertEqual(self.review(off=offsets(*positions))["reason"],reason)

    def test_mapping_counts_and_description(self):
        for rows,reason in ((((2,2,1),),"sample_to_chunk_order"),
            (((1,2,1),(1,2,1)),"sample_to_chunk_order"),
            (((1,2,1),(4,2,1)),"sample_to_chunk_order"),
            (((1,2,2),),"sample_description_unsupported"),
            (((1,3,1),),"excess_mapped_samples"),
            (((1,1,1),),"incomplete_mapped_samples")):
            self.assertEqual(self.review(sc=mapping(*rows))["reason"],reason)
        self.assertEqual(self.review(sz=sizes(5))["reason"],"sample_count_differs")

    def test_malformed_and_budget(self):
        self.assertEqual(self.review(sz=sizes(6)+b"x")["reason"],"layout_table_extent")
        self.assertEqual(self.review(sc=b"")["reason"],"malformed_layout_table")
        self.assertEqual(self.review(off=struct.pack(">II",1,3)+offsets(100,110,200)[8:])["reason"],
                         "layout_version_or_flags")
        with patch("cliplard.mov_chunk_layout.MAX_CHUNKS",2):
            self.assertEqual(self.review()["reason"],"layout_table_budget")
        with self.assertRaises(ValueError):
            self.review(mdat_ranges=((100,200),(150,300)))
        with self.assertRaises(ValueError):
            self.review(expected_samples=True)

    def test_large_pcm_count_is_arithmetic_not_per_sample_iteration(self):
        count=115200000
        r=review_chunks(sizes(count),mapping((1,count,1)),offsets(100),offset_width=4,
            source_size=300000000,mdat_ranges=((100,300000000),),expected_samples=count,
            expected_fixed_size=2)
        self.assertEqual((r["status"],r["checked_chunks"],r["covered_bytes"]),
                         ("matched",1,230400000))
