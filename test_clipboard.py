"""Test isolé du presse-papier (sans Qt, sans thread), pour savoir si le
problème vient de l'API Windows elle-même ou d'autre chose.

Usage :
    python test_clipboard.py
"""
import winapi

text = "/invite Demotwo"
print(f"Écriture dans le presse-papier : {text!r}")
ok = winapi.set_clipboard_text(text)
print("set_clipboard_text a renvoyé :", ok)

read_back = winapi.get_clipboard_text()
print("Relecture du presse-papier     :", repr(read_back))

if read_back == text:
    print("=> OK : le presse-papier fonctionne correctement.")
else:
    print("=> ECHEC : le texte relu ne correspond pas à ce qui a été écrit.")
