"""Actual managed WebM encoder and privacy regression checks."""
from test_effects_blends import *
background=importlib.import_module("render_checks.render.background")

class EncoderTests(unittest.TestCase):
    def test_unavailable_progress_keeps_previous_timestamp(self):
        self.assertIsNone(background.progress_time_us("N/A"))
        self.assertEqual(background.progress_time_us("12345"),12345)
        self.assertEqual(background.progress_time_us("-100"),0)
        with self.assertRaises(ValueError):
            background.progress_time_us("corrupt")
    def test_known_missing_dependency_identifier(self):
        self.assertEqual(background.missing_dependency(ModuleNotFoundError(name="fontTools.ttLib")),"fontTools.ttLib")
        self.assertEqual(background.missing_dependency(ModuleNotFoundError(name="brotli")),"brotli")
    def test_missing_dependency_privacy(self):
        for name in ("C:/Users/private/fontTools.py","secret_person","fontTools."+("x"*100),"fontTools.bad/path"):
            self.assertIsNone(background.missing_dependency(ModuleNotFoundError(name=name)))
        self.assertIsNone(background.missing_dependency(ValueError("private path")))
    def test_private_stderr_never_returned(self):
        raw=b"C:/Users/private/secret.wav Error encoding a frame"
        proof=background.encoder_diagnostic(raw,1)
        self.assertEqual(proof["categories"],["encoder_frame_failure"])
        self.assertNotIn("private",json.dumps(proof))
        self.assertEqual(proof["stderr_bytes"],len(raw))
    def test_bounded_diagnostics(self):
        proof=background.encoder_diagnostic(b"x"*300000,1)
        self.assertEqual(proof["stderr_bytes"],262144)
    def test_background_encoder_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"test.webm"
            result=subprocess.run([EXE,"-nostdin","-hide_banner","-v","error","-xerror","-y",
                "-f","lavfi","-i","color=s=1280x720:r=30:d=2",
                "-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                "-map","0:v","-map","1:a","-frames:v","60","-threads","2",
                "-c:v","libvpx-vp9","-pix_fmt","yuv444p","-lossless","1","-deadline","good","-cpu-used","4",
                "-b:v","0","-colorspace","bt709","-color_primaries","bt709",
                "-color_trc","iec61966-2-1","-color_range","tv","-c:a","libopus","-b:a","192k",
                "-ar","48000","-ac","2","-fps_mode","passthrough","-progress","pipe:1",
                "-nostats","-f","webm",str(out)],capture_output=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            self.assertGreater(out.stat().st_size,64)
            metadata=json.loads(subprocess.run([PROBE,"-v","error","-select_streams","v:0",
                "-show_streams","-of","json",str(out)],capture_output=True,check=True,timeout=30).stdout)["streams"][0]
            self.assertEqual(metadata["codec_name"],"vp9")
            self.assertEqual(metadata["pix_fmt"],"yuv444p")
            self.assertEqual(metadata["color_space"],"bt709")
            self.assertEqual(metadata["color_range"],"tv")

    def test_exact_audio_graph(self):
        import wave,struct
        request=json.loads("{\"schema_version\":1,\"sequence\":{\"aspect\":\"16:9\",\"clips\":[{\"fadeIn\":0.5,\"fadeOut\":0.5,\"id\":\"fade\",\"in\":1,\"mediaId\":\"9116b088c8014519ab274fc532300d2e\",\"out\":3,\"speed\":1,\"start\":0,\"track\":\"A1\",\"volume\":0.5},{\"id\":\"overlap\",\"in\":0,\"mediaId\":\"9116b088c8014519ab274fc532300d2e\",\"out\":2,\"speed\":2,\"start\":1,\"track\":\"A1\",\"volume\":0.25},{\"id\":\"muted\",\"in\":0,\"mediaId\":\"9116b088c8014519ab274fc532300d2e\",\"out\":4,\"speed\":1,\"start\":0,\"track\":\"A2\",\"volume\":1}],\"ga\":{},\"id\":\"58e16759131d43aa\",\"inPt\":0,\"lanes\":[{\"hide\":false,\"id\":\"V1\",\"lock\":false,\"main\":true,\"mute\":false},{\"hide\":true,\"id\":\"A1\",\"lock\":false,\"mute\":false},{\"hide\":false,\"id\":\"A2\",\"lock\":false,\"mute\":true}],\"markers\":[],\"name\":\"Trailer 1\",\"outPt\":2,\"target\":24,\"vMode\":\"trailer\"},\"media\":[{\"asset_ref\":\"91d51ed672fc4636945642c84f3fec91\",\"audio_channels\":1,\"audio_codec\":\"pcm_s16le\",\"audio_sample_rate\":48000,\"codec\":\"pcm_s16le\",\"container\":\"wav\",\"decode_verified\":true,\"duration\":4,\"fps\":null,\"frame_refs\":[],\"h\":0,\"has_audio\":true,\"hue\":48,\"id\":\"9116b088c8014519ab274fc532300d2e\",\"ingest_job_id\":\"e32600799bd24bdb963ede1369a10ca8\",\"ingest_status\":\"ready\",\"kind\":\"audio\",\"linked_source_id\":\"91d51ed672fc4636945642c84f3fec91\",\"metadata_origin\":\"managed_ffprobe\",\"metadata_sha256\":\"0db2f7cf6afa2394eae9b117ad5684c91373d359e70e61f4eab0ac27d238d4a5\",\"metadata_verified\":true,\"mime\":\"audio/wav\",\"name\":\"audio-source.wav\",\"nativeFPS\":null,\"preview_origin\":\"managed_ffmpeg\",\"preview_sha256\":\"0db2f7cf6afa2394eae9b117ad5684c91373d359e70e61f4eab0ac27d238d4a5\",\"probe_version\":\"ffprobe version n9.0.1-11-ge47273f4d9-20260831 Copyright (c) 2007-2026 the FFmpeg developers\",\"probed_at\":1791778192517,\"proxy_asset_ref\":null,\"sha256\":\"0db2f7cf6afa2394eae9b117ad5684c91373d359e70e61f4eab0ac27d238d4a5\",\"size\":384044,\"source_kind\":\"linked\",\"source_stat\":{\"device\":\"9256038997414536686\",\"inode\":\"16888498607107773\",\"mtime_ns\":\"1791778177708686200\",\"size\":\"384044\"},\"timebase\":null,\"video_codec\":null,\"w\":0,\"wave_ref\":\"85bb0ee9c10143c7b183ee86348788bd\"}],\"range\":{\"start\":0,\"end\":2,\"duration\":2},\"output\":{\"container\":\"webm\",\"fps\":\"30\",\"width\":1280,\"height\":720,\"video_bitrate\":8000000,\"chunk_ms\":250,\"mime_candidates\":[\"video/webm;codecs=vp9,opus\",\"video/webm;codecs=vp8,opus\",\"video/webm\"]},\"composition\":{\"renderer\":\"source-canvas\",\"reverse_visible_lanes\":true,\"hidden_lane_audio\":true,\"source_clip_defaults\":{\"speed\":1,\"volume\":1,\"muted\":false,\"fadeIn\":0,\"fadeOut\":0,\"opacity\":1,\"scale\":1,\"x\":0,\"y\":0,\"rot\":0,\"flip\":false,\"fit\":\"contain\",\"exp\":1,\"con\":1,\"sat\":1,\"temp\":0,\"blend\":\"source-over\",\"effect\":\"none\",\"trans\":\"none\",\"transDur\":0.5},\"adjacent_transition_tolerance\":0.05},\"source\":{\"project_id\":\"2abb4aa49ae3457e\",\"sequence_id\":\"58e16759131d43aa\",\"revision\":5},\"sha256\":\"58be3157d385e7e3ac304d6cbd10d88baa6026fe8c0beca8854013d4571e00eb\"}")
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"source.wav"
            with wave.open(str(source),"wb") as stream:
                stream.setparams((1,2,48000,0,"NONE","not compressed"))
                stream.writeframes(struct.pack("<h",4096)*192000)
            plan=graphmod.compile_graph(request,{request["media"][0]["id"]:source})
            out=Path(tmp)/"audio.webm"
            result=subprocess.run([EXE,"-nostdin","-hide_banner","-v","error","-xerror","-y",
                "-filter_complex_threads","1",*plan["input_arguments"],
                "-filter_complex",plan["filter_complex"],"-map","[vout]","-map","[aout]",
                "-frames:v",str(plan["frame_count"]),"-threads","2",
                "-c:v","libvpx-vp9","-pix_fmt","yuv444p","-lossless","1","-deadline","good","-cpu-used","4",
                "-b:v","0","-colorspace","bt709","-color_primaries","bt709",
                "-color_trc","iec61966-2-1","-color_range","tv","-c:a","libopus","-b:a","192k",
                "-ar","48000","-ac","2","-fps_mode","passthrough","-progress","pipe:1",
                "-nostats","-f","webm",str(out)],capture_output=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            for line in result.stdout.decode().splitlines():
                if line.startswith("out_time_us="):
                    background.progress_time_us(line.partition("=")[2])
            self.assertGreater(out.stat().st_size,64)

if __name__=="__main__":
    unittest.main(verbosity=2)
