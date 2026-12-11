"""Check frame timing, baked masks and both audio export modes."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import media


def main():
    with TemporaryDirectory(prefix="redactor-check-", dir=media.WORK) as directory:
        source = Path(directory) / "source.mp4"
        subprocess.run([
            str(media.FFMPEG), "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=size=160x96:rate=8:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source),
        ], check=True)
        video = source.read_bytes()
        info = media.video_info(video)
        assert info["hasAudio"] and info["duration"] == 2
        assert info["scanEveryFrame"]
        left, right = [0.10, 0.10, 0.30, 0.40], [0.50, 0.10, 0.70, 0.40]
        detections = iter([[], [("face", left)]] + [[]] * 14)
        with patch.object(media, "detect_objects", side_effect=lambda *_: next(detections)) as detector:
            found = media.video_findings(video, info, {"face"})
            assert detector.call_count == 16
        assert len(found) == 1 and found[0]["keys"] == [[0.125, left]]
        middle = media.box_at(0.75, [0.5, 1], [left, right])
        assert all(abs(a - b) < 1e-9 for a, b in zip(middle, [0.30, 0.10, 0.50, 0.40]))
        mask = {"effect": "solid", "start": 0.5, "end": 1, "keys": [[0.5, left], [1, right]]}
        for keep_audio in (False, True):
            output = source.with_name(f"output-{keep_audio}.mp4")
            output.write_bytes(media.export_video(video, info, [mask], keep_audio))
            exported = media.video_info(output.read_bytes())
            assert exported["hasAudio"] is keep_audio and exported["duration"] == 2
            with media.read_frames(output, 160, 96, "8") as frames:
                decoded = list(frames)
            assert len(decoded) == 16
            for index, x in [(4, 32), (6, 64), (8, 96)]:
                region = decoded[index][14:26, x - 4:x + 4]
                assert region.max() < 18 and region.mean() < 3
            assert decoded[1][14:26, 28:36].max() > 40
    print("OK: interpolated masks, interval boundaries, video frame count, and audio options.")


if __name__ == "__main__":
    main()
