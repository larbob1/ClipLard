import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from cliplard.storage import database
from cliplard.resources import Resources,GIB
from cliplard.media_slots import media_slot,list_slots,clear_stopped_slot,ResourceDeferred,sample_media
from cliplard.campaigns import create_campaign,update_campaign,set_paused
from cliplard.campaign_discovery import add_source,enable_source
from cliplard.jobs import enqueue_due,claim


class SlotTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.good=Resources(30*GIB,8*GIB,10,10,2*GIB)

    def test_slot_visible_and_exclusive_across_connections(self):
        with database(self.data) as conn:
            with media_slot(conn,"render",self.good):
                self.assertFalse(conn.in_transaction)
                with database(self.data) as other:
                    self.assertEqual(len(list_slots(other)),1)
                    with self.assertRaises(ResourceDeferred):
                        with media_slot(other,"inspect",self.good):
                            self.fail("Unexpected second slot")
            self.assertEqual(list_slots(conn),[])

    def test_exception_rolls_back_and_releases(self):
        with database(self.data) as conn:
            with self.assertRaises(RuntimeError):
                with media_slot(conn,"transcribe",self.good):
                    create_campaign(conn,"Rollback")
                    raise RuntimeError("fixture")
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0],0)

    def test_gpu_and_disk_denial(self):
        with database(self.data) as conn:
            with self.assertRaises(ResourceDeferred):
                with media_slot(conn,"render",Resources(30*GIB,8*GIB,10),requires_gpu=True):
                    self.fail("GPU unknown")
            self.assertEqual(list_slots(conn),[])

    def test_discovery_shares_limit(self):
        folder=self.root/"media"
        folder.mkdir()
        with database(self.data) as conn:
            campaign=create_campaign(conn,"Queue").id
            update_campaign(conn,campaign,automation_mode="semi_automatic")
            set_paused(conn,campaign,False)
            source=add_source(conn,campaign,folder)
            enable_source(conn,source.id,True)
            enqueue_due(conn,100)
        with database(self.data) as conn:
            with media_slot(conn,"render",self.good,clock=lambda:100):
                with database(self.data) as other:
                    self.assertIsNone(claim(other,100))
            job=claim(conn,100)
            self.assertIsNotNone(job)
        with database(self.data) as conn:
            with self.assertRaises(ResourceDeferred):
                with media_slot(conn,"render",self.good,clock=lambda:100):
                    self.fail("Discovery active")

    def test_explicit_stopped_recovery(self):
        with database(self.data) as conn:
            conn.execute("INSERT INTO media_slots VALUES ('old','render',100)")
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                clear_stopped_slot(conn,"old")
            self.assertTrue(clear_stopped_slot(conn,"old",confirmed=True)["cleared"])
            self.assertEqual(list_slots(conn),[])

    def test_destination_and_temp_volume_minimum(self):
        with patch("cliplard.media_slots.sample_resources",return_value=self.good),patch(
                "cliplard.media_slots.shutil.disk_usage",side_effect=[SimpleNamespace(free=25*GIB),SimpleNamespace(free=2*GIB)]):
            sample=sample_media(self.root,destination=self.root/"clip.mp4")
        self.assertEqual(sample.free_disk_bytes,2*GIB)

    def test_memory_estimate_and_thermal_gate_before_reservation(self):
        from cliplard.resources import ModelMemoryEstimate
        estimate=ModelMemoryEstimate("a"*64,"cuda",GIB,3*GIB)
        with database(self.data) as conn:
            with self.assertRaises(ResourceDeferred) as error:
                with media_slot(conn,"transcribe",self.good,requires_gpu=True,
                                memory_estimate=estimate,max_gpu_temperature_c=85):
                    self.fail("Should defer")
            self.assertEqual(set(error.exception.reasons),{"vram_low","temperature_unknown"})
            self.assertEqual(list_slots(conn),[])
