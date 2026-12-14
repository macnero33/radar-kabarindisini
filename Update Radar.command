#!/bin/bash
# Klik dua kali file ini untuk mengambil berita terbaru dan membuka Radar.
cd "$(dirname "$0")"
python3 radar.py && open radar.html
