"""Synthetic advisory text editing; never invoke media or write a database."""
import hashlib
import unittest

from cliplard.advisory_caption_text import preview
from cliplard.advisory_edit_recipe import build,decode
from cliplard.captions import Cue,encode_srt
from cliplard.long_transcription import _encode,_hash


class AdvisoryCaptionTextTests(unittest.TestCase):
    def setUp(self):
        self.cues=(Cue(0,800,"First."),Cue(1000,1800,"Second."))
        self.recipe,self.digest,self.compatibility=self.fixture(self.cues)
        self.base=self.render()

    def fixture(self,cues):
        payload=encode_srt(cues,duration_ms=2000) if cues else b""
        identity={"schema_version":1,"kind":"advisory-caption-trim-v1","campaign_id":"a"*32,"run_id":"b"*32,
            "review_sha256":"c"*64,"proposal_sha256":"d"*64,"lineage_sha256":"e"*64,"clip_transcript_sha256":"f"*64,
            "simulated":True,"all_completed_windows_have_evidence":False,"source_audio_ms":603000,
            "proposal_source_start_ms":600000,"proposal_source_end_ms":603000,"trim_start_ms":1000,
            "trim_end_ms":3000,"source_start_ms":601000,"source_end_ms":603000,"duration_ms":2000,
            "mode":"segments","cue_count":len(cues),"cue_coverage_ms":sum(c.end_ms-c.start_ms for c in cues),
            "cue_intervals_sha256":_hash(_encode([[601000+c.start_ms,601000+c.end_ms] for c in cues])),
            "srt_sha256":hashlib.sha256(payload).hexdigest() if cues else None,"srt_bytes":len(payload)}
        report={**identity,"compatibility_sha256":_hash(_encode(identity)),"expected_compatibility_matched":True,
            "read_only":True,"advisory_only":True,"caption_timing_checked":True,"srt_compatible":bool(cues),
            **{k:False for k in ("runtime_verified","media_duration_verified","editing_authorized","caption_export_authorized",
                "candidate_creation_authorized","rendering_enabled","publishing_enabled")}}
        raw,digest=build(report,min_ms=1000,target_ms=3000,max_ms=4000,limit=5)
        return decode(raw,digest),digest,report

    def render(self,**options):
        return preview(self.recipe,self.digest,self.compatibility,self.cues,**options)

    def patch(self,index,text):
        return {"index":index,"expected_cue_sha256":self.base["cues"][index]["original_cue_sha256"],"text":text}

    def test_text_only_correction_preserves_absolute_origin(self):
        patch=self.patch(1,"Corrected café.")
        result=self.render(replacements=[patch],expected_base_sha256=self.base["base_sha256"])
        self.assertEqual(result["base_sha256"],self.base["base_sha256"])
        self.assertNotEqual(result["revision_sha256"],self.base["revision_sha256"])
        self.assertEqual(result["changed_count"],1)
        self.assertEqual(result["cues"][0],self.base["cues"][0])
        self.assertEqual(result["cues"][1],{**self.base["cues"][1],"text":"Corrected café.","manually_changed":True})
        self.assertEqual((result["cues"][1]["source_start_ms"],result["cues"][1]["source_end_ms"]),(602000,602800))
        self.assertEqual(self.cues[1].text,"Second.")
        self.assertNotEqual(result["srt_sha256"],self.base["srt_sha256"])
        self.assertEqual(self.render(replacements=[patch],expected_base_sha256=self.base["base_sha256"]),result)
        for key in ("persisted","transcript_modified","current_eligibility_checked","editing_authorized","rendering_enabled","publishing_enabled"):
            self.assertIs(result[key],False)

    def test_invalid_patches_and_original_mismatch(self):
        first=self.patch(0,"Corrected.")
        second=self.patch(1,"Corrected again.")
        for patches in ([first,first],[second,first],[{**first,"index":True}],[{**first,"index":2}],
                        [{**first,"expected_cue_sha256":"0"*64}],[{**first,"start_ms":1}],
                        [{**first,"text":"First."}]):
            with self.subTest(patches=patches),self.assertRaises(ValueError):
                self.render(replacements=patches,expected_base_sha256=self.base["base_sha256"])
        for text in (""," ","bad\nline","<tag>","{tag}","a  b"," a","x"*501,"a\u202eb","-->","\ud800"):
            with self.subTest(text=repr(text)),self.assertRaises(ValueError):
                self.render(replacements=[self.patch(0,text)],expected_base_sha256=self.base["base_sha256"])
        with self.assertRaises(ValueError):
            self.render(replacements=[first])
        with self.assertRaises(ValueError):
            self.render(replacements=[first],expected_base_sha256="0"*64)
        with self.assertRaises(ValueError):
            preview(self.recipe,self.digest,self.compatibility,(Cue(0,800,"Different."),self.cues[1]))
        with self.assertRaises(ValueError):
            preview(self.recipe,self.digest,{**self.compatibility,"cue_count":1},self.cues)
        with self.assertRaises(ValueError):
            preview(self.recipe,"0"*64,self.compatibility,self.cues)

    def test_empty_and_editor_bounds(self):
        recipe,digest,report=self.fixture(())
        empty=preview(recipe,digest,report,())
        self.assertEqual(empty["cues"],[])
        self.assertIsNone(empty["srt_sha256"])
        long_cues=(Cue(0,800,"x"*501),)
        recipe,digest,report=self.fixture(long_cues)
        with self.assertRaises(ValueError):
            preview(recipe,digest,report,long_cues)


    def test_page_wire_bound_and_disjoint_cue_indices(self):
        import json
        from cliplard.advisory_caption_pages import _page,MAX_RESPONSE_BYTES
        # Non-BMP characters become 12 ASCII bytes each under default JSON.
        cues=tuple(Cue(i*50,i*50+40,"😀"*500) for i in range(17))
        recipe,digest,compatibility=self.fixture(cues)
        report=preview(recipe,digest,compatibility,cues)
        pages=[_page(report,recipe["campaign_id"],recipe["lineage_sha256"],
            recipe["compatibility_sha256"],i) for i in range(3)]
        self.assertEqual([len(page["cues"]) for page in pages],[8,8,1])
        self.assertEqual([cue["index"] for page in pages for cue in page["cues"]],list(range(17)))
        for page in pages:
            self.assertLessEqual(len((json.dumps(page)+"\n").encode("utf-8")),MAX_RESPONSE_BYTES)
            self.assertEqual(page["base_sha256"],report["base_sha256"])


    def test_bounded_correction_request_envelope(self):
        import json
        from cliplard.advisory_caption_pages import parse_correction_request,MAX_INPUT
        request={"page":0,"expected_base_sha256":self.base["base_sha256"],"replacements":[self.patch(0,"New.")]}
        self.assertEqual(parse_correction_request(json.dumps(request)),request)
        self.assertEqual(parse_correction_request(json.dumps({**request,"replacements":[]}))["replacements"],[])
        for change in ({"page":True},{"page":250},{"expected_base_sha256":None},{"replacements":None},
            {"replacements":[self.patch(0,"New."),self.patch(0,"Other.")]},
            {"replacements":[{**self.patch(0,"New."),"index":2000}]},
            {"replacements":[{**self.patch(0,"New."),"text":True}]},{"path":"private"}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                parse_correction_request(json.dumps({**request,**change}))
        for raw in ('{"page":0,"page":1}'," "* (MAX_INPUT+1),"[NaN]",json.dumps({**request,
                "replacements":[self.patch(0,"\ud800")]})):
            with self.assertRaises(ValueError):
                parse_correction_request(raw)
