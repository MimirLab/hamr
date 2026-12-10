"""Measure word boundaries in the isolated CPU speech-checking environment."""
import os
import json
import subprocess
import sys
import time

import numpy as np
from faster_whisper import WhisperModel


def transcribe(model, item):
    started = time.monotonic()
    pcm = subprocess.run(
        ['ffmpeg','-v','error','-f','s16le','-ar','24000','-ac','1','-i',item['path'],
         '-ar','16000','-ac','1','-f','f32le','pipe:1'],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True, env=dict(os.environ)).stdout
    audio = np.frombuffer(pcm,dtype='<f4')
    segments, _ = model.transcribe(audio,language='en',beam_size=5,condition_on_previous_text=False,
                                   initial_prompt=None,vad_filter=False,word_timestamps=True)
    segments = list(segments)
    full = ' '.join(segment.text.strip() for segment in segments)
    aligned = []
    for segment in segments:
        words = segment.words or []
        if ''.join(word.word for word in words).split() != segment.text.split():
            row = {'text':full,'segments':[],'timing_kind':'unavailable'}
            break
        aligned.extend({'text':word.word.strip(),'start':word.start,'end':word.end,
                        'avg_logprob':segment.avg_logprob} for word in words if word.word.strip())
    else:
        row = {'text':' '.join(word['text'] for word in aligned),'segments':aligned}
    return {**row,'utterance':item['utterance'],'seconds':time.monotonic()-started}


def main():
    request = json.load(sys.stdin)
    model = WhisperModel(request['model'],device='cpu',compute_type='int8',cpu_threads=2,local_files_only=True)
    print(json.dumps({'rows':[transcribe(model,item) for item in request['clips']]}))


if __name__=='__main__':
    main()
