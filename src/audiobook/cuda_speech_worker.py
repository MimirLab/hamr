"""Owned serial worker for the pinned official CUDA Breeze runtime."""

from argparse import ArgumentParser
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

ADAPTER = 'breeze-cuda-http-v1'
SAMPLE_RATE = 24_000
MAX_FRAMES = 1500
MAX_SEQ_LEN = 2048
MAX_REFERENCE_BYTES = SAMPLE_RATE * 2 * 60 + 4096
MAX_AUDIO_BYTES = SAMPLE_RATE * 2 * 120
FIELDS = {'text', 'instruction', 'ref_text', 'seed', 'cfg_scale', 'split_chars', 'max_new_tokens'}
REQUIRED = {'text', 'seed', 'cfg_scale', 'split_chars', 'max_new_tokens'}


def request_digest(fields, reference_sha256):
    identity = json.dumps([fields, reference_sha256], sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(identity.encode()).hexdigest()


def render(runtime, inputs, seed):
    """Buffer a bounded take until the decoder has finished and closed its state."""
    import numpy as np

    frames = 0

    def advanced(_):
        nonlocal frames
        frames += 1

    pcm = bytearray()
    with closing(runtime.iter_audio_chunks(inputs, seed=seed, token_observer=advanced)) as chunks:
        for chunk in chunks:
            if chunk.sample_rate != SAMPLE_RATE or chunk.audio.ndim != 1 or not np.isfinite(chunk.audio).all():
                raise ValueError('Invalid decoder audio')
            samples = np.clip(np.rint(chunk.audio * 32768), -32768, 32767).astype('<i2')
            pcm.extend(samples.tobytes())
            if len(pcm) >= MAX_AUDIO_BYTES:
                raise ValueError('Take exceeded the audio budget')
    # Upstream also exits its iterator when the input context or generation cap
    # runs out. A normal EOF at either limit cannot attest a complete reading.
    prompt_length = runtime._backbone_graph._prefill_len
    if not pcm or not 0 < frames < min(MAX_FRAMES, MAX_SEQ_LEN - prompt_length - 1):
        raise ValueError('Decoder reached a limit before completing the take')
    return bytes(pcm), frames


def main():
    import torch
    import uvicorn
    from breeze_infer.runtime import load_runtime, set_all_seeds, update_generation_config_for_breeze
    from breeze_infer.templates import get_template, prepare_inputs, select_template_name
    from fastapi import FastAPI, HTTPException, Request, Response
    from models.fast_streaming import FastBreezeStreamingRuntime, FastStreamingConfig
    from models.warmup_profile import load_warmup_profile
    from dataclasses import replace
    from starlette.datastructures import UploadFile

    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--warmup', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--identity', required=True)
    parser.add_argument('--device-bytes', type=int, required=True)
    args = parser.parse_args()
    device = 'cuda:0'
    if (torch.__version__ != '2.9.1+cu128' or torch.version.cuda != '12.8'
            or not torch.cuda.is_available() or torch.cuda.get_device_capability(0) != (12, 0)
            or torch.cuda.get_device_name(0) != 'NVIDIA GeForce RTX 5090' or not torch.cuda.is_bf16_supported()):
        raise RuntimeError('The qualified RTX 5090 CUDA 12.8 device is unavailable.')
    torch.cuda.set_device(0)
    if torch.cuda.mem_get_info(0)[0] < args.device_bytes:
        raise RuntimeError('The qualified CUDA recipe needs more free device memory.')
    tokenizer, model, codec = load_runtime(args.model, device=device, attn_implementation='eager')
    update_generation_config_for_breeze(model)
    model_parameters = tuple(model.parameters())
    codec_parameters = tuple(codec.model.parameters())
    if (not model_parameters or not codec_parameters
            or any(str(tensor.device) != device for tensor in (*model_parameters, *codec_parameters))
            or any(tensor.dtype != torch.bfloat16 for tensor in model_parameters)):
        raise RuntimeError('The CUDA model or codec did not enter its qualified placement.')
    config = FastStreamingConfig(max_new_tokens=MAX_FRAMES, max_seq_len=MAX_SEQ_LEN,
                                 fast_backbone_decode=True, fast_depth_decoder=True, fast_codec=True)
    runtime = FastBreezeStreamingRuntime(model, codec, config, tokenizer=tokenizer)
    profile = replace(load_warmup_profile(args.warmup), codec_chunk_frames=runtime.codec_chunk_frames)
    runtime.warmup_from_profile(profile)
    if runtime.sample_rate != SAMPLE_RATE:
        raise RuntimeError('The CUDA runtime returned an unexpected sample rate.')
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get('/health')
    async def health():
        return {'sample_rate': SAMPLE_RATE, 'adapter': ADAPTER, 'identity': args.identity,
                'actual_device': 'CUDA: NVIDIA GeForce RTX 5090'}

    @app.post('/v1/audio/speech')
    async def speech(request: Request):
        try:
            size = int(request.headers.get('content-length', ''))
        except ValueError:
            size = 0
        if not 0 < size <= MAX_REFERENCE_BYTES + 8192:
            raise HTTPException(413, 'CUDA synthesis request exceeds the request bounds.')
        async with request.form(max_files=1, max_fields=len(FIELDS), max_part_size=4096) as form:
            fields = {}
            reference = b''
            seen = set()
            for name, value in form.multi_items():
                if name in seen:
                    raise HTTPException(400, 'Duplicate synthesis field.')
                seen.add(name)
                if name == 'ref_audio' and isinstance(value, UploadFile):
                    reference = await value.read(MAX_REFERENCE_BYTES + 1)
                elif name in FIELDS and isinstance(value, str):
                    fields[name] = value
                else:
                    raise HTTPException(400, 'Unsupported synthesis field.')
        try:
            scale = float(fields['cfg_scale'])
            seed = int(fields['seed'])
            if (not REQUIRED <= fields.keys() or not fields['text'].strip() or fields['split_chars'] != '0'
                    or int(fields['max_new_tokens']) != MAX_FRAMES or not math.isfinite(scale) or not 1 <= scale <= 4
                    or not 0 <= seed < 2**32 or bool(reference) != bool(fields.get('ref_text', '').strip())
                    or len(reference) > MAX_REFERENCE_BYTES):
                raise ValueError('Unsupported request')
        except (KeyError, ValueError) as exc:
            raise HTTPException(400, 'Invalid CUDA synthesis request.') from exc

        synthesis = {'text': fields['text'], 'speaker': 'S0'}
        if instruction := fields.get('instruction'):
            synthesis['instruction'] = instruction
        with TemporaryDirectory(dir=args.scratch, prefix='cuda-speech-') as folder:
            if reference:
                reference_path = Path(folder) / 'reference.wav'
                reference_path.write_bytes(reference)
                synthesis.update(ref_audio_path=str(reference_path), ref_text=fields['ref_text'])
            try:
                set_all_seeds(seed)
                template = get_template(select_template_name(synthesis))
                inputs = prepare_inputs(tokenizer, codec, model, [synthesis], template, guidance_scale=scale,
                                        guidance_scale_ref=None, guidance_scale_ins=None)
                pcm, frames = render(runtime, inputs, seed)
            except ValueError as exc:
                print(f'CUDA speech rejected: {type(exc).__name__}', flush=True)
                raise HTTPException(422, 'CUDA speech did not complete.') from exc
            except RuntimeError as exc:
                print(f'CUDA speech failed: {type(exc).__name__}', flush=True)
                raise HTTPException(500, 'CUDA speech runtime failed.') from exc
        reference_sha256 = hashlib.sha256(reference).hexdigest() if reference else None
        return Response(pcm, media_type='audio/pcm', headers={
            'X-Sample-Rate': str(SAMPLE_RATE), 'X-Sample-Format': 's16le',
            'X-Hamr-PCM-SHA256': hashlib.sha256(pcm).hexdigest(),
            'X-Hamr-Request-SHA256': request_digest(fields, reference_sha256),
            'X-Hamr-Generated-Frames': str(frames),
        })

    uvicorn.run(app, host='127.0.0.1', port=args.port, access_log=False)


if __name__ == '__main__':
    main()
