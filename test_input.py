"""Test isolé de l'envoi de touches, hors du reste de DofusMulti.

Usage :
    python test_input.py

Clique dans la fenêtre à tester (Bloc-notes ou Dofus) pendant le compte à
rebours, puis regarde ce qui apparaît.
"""
import time

import winapi

print("Clique dans la fenêtre à tester (le champ de chat de Dofus, ou le Bloc-notes).")
for i in (3, 2, 1):
    print(i, "...")
    time.sleep(1)

print("Envoi de : Entrée")
try:
    winapi.send_vk(0x0D)
except OSError as e:
    print("ECHEC :", e)
time.sleep(0.5)

print("Envoi de : bonjour123")
try:
    for ch in "bonjour123":
        winapi.send_char(ch)
        time.sleep(0.02)
except OSError as e:
    print("ECHEC :", e)

print("Terminé. As-tu vu 'bonjour123' apparaître dans la fenêtre ciblée ?")
