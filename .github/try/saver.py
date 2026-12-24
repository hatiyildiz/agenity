#!/usr/bin/env python3
"""An agent that saves its work at SIGTERM: it needs as many seconds as the file `need` beside it says. It notes what it gets."""
import os, signal, sys, time
need = float(open('need').read()); log = open('noted', 'a'); began = 0


def note(w): log.write(f'{time.time():.2f} {w}\n'); log.flush()


def term(s, f):
    global began
    note(f'signal {signal.Signals(s).name}')
    if s == signal.SIGHUP or began: return
    began = time.time()
    while time.time() < began + need: time.sleep(.1); note('saving')
    note('SAVED'); os._exit(0)


for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP): signal.signal(s, term)
note(f'starts pid {os.getpid()} uid {os.getuid()}'); print('ready', flush=True)
while True: time.sleep(.2)
