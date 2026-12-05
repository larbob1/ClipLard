import unittest
from cliplard.captions import Cue
from cliplard.caption_styles import encode_ass


class CaptionStyleTests(unittest.TestCase):
    def test_styles_and_relative_timing(self):
        cues=(Cue(101,999,"A synthetic example."),)
        for style in ("outline","box"):
            output=encode_ass(cues,duration_ms=1000,style=style)
            self.assertIn(b"PlayResX: 1080",output)
            self.assertIn(b"0:00:00.11,0:00:00.99",output)
            self.assertIn(b"A synthetic example.",output)
        self.assertNotEqual(encode_ass(cues,duration_ms=1000,style="outline"),
                            encode_ass(cues,duration_ms=1000,style="box"))

    def test_untrusted_markup_is_neutralized(self):
        output=encode_ass((Cue(0,1000,r"{\pos(1,2)} <b>"),),duration_ms=1000,style="outline")
        self.assertNotIn(b"{",output)
        self.assertNotIn(b"\\pos",output)
        self.assertNotIn(b"<b>",output)

    def test_wrapping_and_limits(self):
        output=encode_ass((Cue(0,1000,"a "*22),),duration_ms=1000,style="box")
        self.assertIn(b"\\N",output)
        for cues in ((),(Cue(0,1000,"a "*100),),(Cue(0,5,"short"),),
                     (Cue(0,900,"a"),Cue(800,1000,"b"))):
            with self.assertRaises(ValueError):
                encode_ass(cues,duration_ms=1000,style="box")
        with self.assertRaises(ValueError):
            encode_ass((Cue(0,1000,"a"),),duration_ms=1000,style="unknown")
