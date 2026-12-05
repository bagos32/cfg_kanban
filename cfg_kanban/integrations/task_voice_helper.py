"""Private, bounded audio decoder. Run with an isolated Python; no Frappe/AWS imports."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import wave
from fractions import Fraction

VERSION = '19.0.2'
FORMATS = {'audio/webm': {'matroska', 'webm'}, 'audio/ogg': {'ogg'},
           'audio/mp4': {'mov', 'mp4', 'm4a', '3gp', '3g2', 'mj2'}, 'audio/wav': {'wav'}}
CODECS = {'opus', 'aac', 'vorbis', 'pcm_s16le', 'pcm_s24le', 'pcm_s32le', 'pcm_f32le', 'pcm_u8'}


def validate(av, request):
    source, output = Path(request['source']), Path(request['output'])
    limit, maximum = request['seconds'], request['maximum_bytes']
    if (type(limit) is not int or not 1 <= limit <= 60 or type(maximum) is not int
            or not 1 <= maximum <= 10*1024*1024 or request['mime'] not in FORMATS
            or not source.is_absolute() or not output.is_absolute() or source.is_symlink()
            or output.exists() or source.parent != output.parent or not source.is_file()
            or not 0 < source.stat().st_size <= maximum):
        raise ValueError('FILE_POLICY')
    original = source.read_bytes()
    total, first, previous, frames = Fraction(0), None, None, 0
    pcm = bytearray()
    # A Python byte stream is the only input. External file/HTTP protocols are disabled.
    with av.open(io.BytesIO(original), mode='r', options={'protocol_whitelist': 'pipe',
            'format_whitelist': 'matroska,webm,mov,ogg,wav', 'probesize': '1048576',
            'analyzeduration': '2000000', 'enable_drefs': '0', 'use_absolute_path': '0'}) as container:
        if (not set(container.format.name.split(',')) & FORMATS[request['mime']]
                or len(container.streams) != 1 or container.streams[0].type != 'audio'):
            raise ValueError('AUDIO_TYPE')
        stream = container.streams[0]
        if stream.codec_context.name not in CODECS:
            raise ValueError('AUDIO_CODEC')
        stream.codec_context.thread_count = 1
        stream.codec_context.options = {'err_detect': 'explode'}
        resampler = av.AudioResampler(format='s16', layout='mono', rate=16000)
        def collect(frame):
            pcm.extend(bytes(frame.planes[0])[:frame.samples*2])
            if len(pcm) > limit*16000*2:
                raise ValueError('DURATION_LIMIT')
        for frame in container.decode(audio=0):
            frames += 1
            if (frames > 10000 or not 0 < frame.sample_rate <= 96000
                    or not 1 <= len(frame.layout.channels) <= 2 or getattr(frame, 'is_corrupt', False)):
                raise ValueError('AUDIO_FRAME')
            duration = Fraction(frame.samples, frame.sample_rate)
            total += duration
            if total > limit:
                raise ValueError('DURATION_LIMIT')
            if frame.pts is not None:
                position = frame.pts * frame.time_base
                if first is None:
                    first = position
                if previous is not None and position < previous:
                    raise ValueError('AUDIO_TIMELINE')
                if position-first+duration > limit:
                    raise ValueError('DURATION_LIMIT')
                previous = position
            frame.pts = None
            for rendered in resampler.resample(frame):
                collect(rendered)
        for rendered in resampler.resample(None):
            collect(rendered)
        if not frames or len(pcm) < 1600:
            raise ValueError('EMPTY_AUDIO')
        codec, detected = stream.codec_context.name, container.format.name
    with wave.open(str(output), 'wb') as target:
        target.setnchannels(1); target.setsampwidth(2); target.setframerate(16000)
        target.writeframes(pcm)
    return dict(duration_seconds=len(pcm)/32000, decoded_seconds=float(total),
        source_sha256=hashlib.sha256(original).hexdigest(), playback_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        source_bytes=len(original), playback_bytes=output.stat().st_size, codec=codec, container=detected)


def main():
    import av
    if av.__version__ != VERSION:
        raise ValueError('DECODER_VERSION')
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (12, 12))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (2*1024*1024, 2*1024*1024))
    if sys.platform != 'darwin':
        resource.setrlimit(resource.RLIMIT_AS, (768*1024*1024, 768*1024*1024))
    request = json.loads(sys.stdin.buffer.read(8193))
    result = {'python_prefix': sys.prefix, 'decoder_version': av.__version__,
        'isolated': bool(sys.flags.isolated), 'system_site_packages': sys.prefix == sys.base_prefix}
    if request.get('operation') == 'validate':
        result.update(validate(av, request))
    elif request.get('operation') != 'inspect':
        raise ValueError('OPERATION')
    print(json.dumps(dict(ok=True, **result)))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Decoder paths, input bytes and library tracebacks do not enter application logs.
        code = str(error) if type(error) is ValueError and str(error).isupper() else 'INVALID_AUDIO'
        print(json.dumps(dict(ok=False, code=code)))
        sys.exit(1)
