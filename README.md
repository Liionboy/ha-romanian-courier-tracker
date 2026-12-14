# Romanian Courier Tracker — 0.1.0-alpha.1

Prototip pentru Home Assistant Core 2026.12.1. Nu a fost încă încărcat într-o instanță reală. Nu este o versiune Marketplace. Copia pentru test este directorul `custom_components/romanian_courier_tracker`. Nu suprascrie o instalare existentă; păstrează backup înainte de test. Nu necesită modificări în configuration.yaml.

## Utilizare propusă pe instanța de test

După încărcarea componentei și repornirea instanței de test: Settings → Devices & services → Add integration → Romanian Courier Tracker. Există un singur registru. Poți lăsa toate opțiunile necompletate și reveni prin Configure. Nu introduce parole în această integrare.

Developer Tools → Actions:

```yaml
action: romanian_courier_tracker.add_package
data:
  awb: '00123456789'
  carrier: SAMEDAY
```

```yaml
action: romanian_courier_tracker.remove_package
data:
  awb: '00123456789'
```

Exemple fictive. AWB: 6–40 caractere ASCII, litere, cifre și cratimă, minimum o cifră. Maximum 300 de înregistrări. Cheia este AWB-ul normalizat, nu perechea firmă + AWB. Două firme explicite diferite pentru același număr produc conflict. Etichetele firmelor nu sunt conectori API. Un AWB local rămâne `unknown` până la potrivirea în contul 17TRACK. Nu presupunem curierul din lungimea AWB-ului.

- IMAP: alege o intrare IMAP existentă, preferabil cu folder dedicat și filtrare antispam, și adrese complete separate prin virgule. Procesează evenimente imap_content pentru acea intrare, nu întreg istoricul. Pentru corpul mesajului trebuie inclus text în evenimentul IMAP. Acceptă un singur AWB distinct etichetat explicit, de exemplu `FAN Courier AWB: 00123456789`. Câmpul From nu autentifică expeditorul. Nu se deschid linkuri sau atașamente. Nu se extrag statusuri din mesaje. Unele formate sau texte trunchiate pot fi ratate.
- 17TRACK: alege opțional o intrare existentă. Citește toate coletele returnate prin `seventeentrack.get_packages` la pornire și din 30 în 30 de minute. Nu adaugă, nu arhivează și nu șterge date în cont. Pentru urmărirea unui AWB nou prin acest furnizor, acesta trebuie înregistrat separat în 17TRACK. Curierul este Other dacă nu există deja o etichetă locală. Nu există autentificare directă FAN/SAMEDAY/Cargus/GLS. La eroare sau dispariție din răspuns, starea afișată devine unknown, nu delivered. Un răspuns invalid sau peste limită oprește actualizarea întregului lot.
- Senzori: Courier total (atribut packages cu ultimele patru caractere), plus contoare pe stări. Nu există încă senzori individuali, card Orbit sau notificări proprii.
- Confidențialitate: AWB-urile complete se păstrează local în .storage, nu criptat de componentă. Protejează backupurile, evenimentele IMAP și istoricul acțiunilor HA. Nu se persistă textul mesajului în registru. Dezactivarea surselor nu șterge coletele. Ștergerea locală nu previne reimportul. La schimbarea contului, pentru izolare elimină întâi intrarea Romanian Courier Tracker (șterge registrul), apoi reconfigurează. Pentru rollback elimină intrarea și apoi numai directorul acestei componente și repornește instanța de test. Nu elimina integrările IMAP/17TRACK.

## Validare

`python3 -m unittest discover -s tests -v` pentru registru și parser, fără instalare HA. Înainte de utilizare: verifică importurile Core, configurare fără surse, persistență la restart, reconfigurare, eveniment IMAP sintetic, sincronizare cu un cont autorizat și eliminare. Nu utiliza credențiale sau AWB-uri reale în teste publice.

Referințe: [IMAP](https://github.com/home-assistant/core/blob/2026.12.1/homeassistant/components/imap/coordinator.py), [17TRACK](https://github.com/home-assistant/core/blob/2026.12.1/homeassistant/components/seventeentrack/services.py), [SDK SAMEDAY pentru expeditor](https://github.com/sameday-courier/php-sdk).
