import os

# Бір сұранысқа бір ағын: параллель сұраныстарда ядролар таласпайды.
os.environ.setdefault("OMP_NUM_THREADS", "1")
