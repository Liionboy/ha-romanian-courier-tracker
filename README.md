# Romanian Courier Tracker · 0.2.0-beta.1

Registru de colete pentru Home Assistant Core **2026.12.1+**, cu două surse opționale de status: evenimente IMAP locale și contul 17TRACK deja configurat în Home Assistant. Poți folosi una sau ambele. **Fără sursă, salvarea unui AWB este doar locală și nu aduce status.**

Nu este un client oficial al curierilor. FAN Courier, SAMEDAY, GLS, Cargus, DPD, Poșta Română și celelalte firme sunt etichete și indicii pentru recunoașterea mesajelor, nu autentificări în aplicațiile lor. 17TRACK decide ce numere poate identifica. Nu există garanție de acoperire pentru un anumit curier. Nicio parolă nu se introduce în această componentă.

## Instalare pe o instanță de test

1. Fă backup. În **Settings → Marketplace → Add from link** introdu `https://github.com/Liionboy/ha-romanian-courier-tracker`. Alege **Integration** dacă ți se cere. Deschide proiectul și instalează versiunea beta. Dacă aceasta nu este oferită, folosește arhiva din Releases: extrage directorul `custom_components/romanian_courier_tracker` sub `/config/custom_components/romanian_courier_tracker` fără dublarea directoarelor. Folosește o singură metodă. Repornește instanța de test după instalarea codului.
2. În **Settings → Devices & services → Add integration** configurează mai întâi [17TRACK](https://www.home-assistant.io/integrations/seventeentrack/) și/sau [IMAP](https://www.home-assistant.io/integrations/imap/) dacă dorești aceste surse. Nu sunt obligatorii pentru registru.
3. Adaugă **Romanian Courier Tracker**. Selectează conturile pe care vrei să le folosești. Pentru IMAP, completează și lista de adrese de expeditor separate prin virgulă. Poți modifica sursele prin **Configure**. Este permis un singur registru.
4. Actualizări: **Settings → Updates** când sunt oferite. [Instrucțiunile oficiale pentru repository personalizat](https://www.home-assistant.io/integrations/marketplace/#custom-repositories).

## Urmărire din Developer Tools → Actions

Înlocuiește numărul fictiv cu propriul AWB, păstrând ghilimelele pentru zerouri inițiale. **`track_package` transmite numărul și eticheta firmei către contul 17TRACK selectat.** Nu este nevoie să adaugi același AWB în două locuri. Acțiunea verifică întâi lista contului, nu trimite din nou un număr existent și recitește lista după înregistrare. Numele curierului este o etichetă, nu o comandă de rutare.

```yaml
action: romanian_courier_tracker.track_package
data:
  awb: '00123456789'
  carrier: SAMEDAY
```

- `romanian_courier_tracker.add_package` cu aceleași câmpuri: salvează **doar local**.
- `romanian_courier_tracker.refresh` fără câmpuri: recitește toate coletele contului. Automat la pornire și din 30 în 30 de minute. `pending: true` înseamnă că înscrierea nu a fost confirmată în lista contului, nu că pachetul este în tranzit. La timeout nu se repetă trimiterea, nici după restart. Verifică întâi contul, apoi actualizează. Doar dacă numărul lipsește, elimină înregistrarea locală înainte de a reîncerca.
- `romanian_courier_tracker.remove_package` cu `awb` elimină înregistrarea locală, **nu** arhivează și nu șterge din 17TRACK. Dacă rămâne în lista returnată poate fi reimportată.

## E-mail fără agregator

Folosește un folder IMAP dedicat, filtrat antispam, cu `text` inclus în evenimentul `imap_content`. Se citesc doar evenimentele viitoare pentru contul și adresele selectate, nu tot istoricul. Câmpul From nu autentifică expeditorul. Nu declanșa acțiuni sensibile pe baza acestor mesaje. Nu se deschid linkuri, nu se salvează corpul mesajului și nu se transmite automat AWB-ul către 17TRACK.

Exemplu de mesaj compatibil (sintetic):

```text
SAMEDAY AWB: 00123456789
Status: În curs de livrare
```

Este necesar un singur AWB distinct, explicit etichetat. Statusul este recunoscut pe o linie separată cu `Status:` sau `Stare:` și o valoare exactă precum `În tranzit`, `În curs de livrare`, `Disponibil pentru ridicare`, `Livrat`, `Nelivrat` sau `Returnat`. Nu interpretăm fraze libere. Mesajele trunchiate sau alte formate pot fi ratate. `Livrat` și `Returnat` sunt finale pentru IMAP. 17TRACK are prioritate când AWB-ul este în răspunsul valid. Dacă dispare sau interogarea eșuează, se afișează ultima stare IMAP cunoscută, altfel `unknown`. O stare IMAP poate fi veche; verifică sursa.

## Dashboard fără plugin suplimentar

Adaugă un card Markdown. Verifică numele efectiv al senzorului în **Developer Tools → States** dacă există conflicte. Exemplu:

```yaml
type: markdown
title: Coletele mele
content: |-
  {% set labels = {'unknown':'Necunoscut', 'out_for_delivery':'În curs de livrare', 'in_transit':'În tranzit', 'delivered':'Livrat', 'ready_to_be_picked_up':'De ridicat', 'undelivered':'Nelivrat', 'returned':'Returnat'} %}
  {% for p in state_attr('sensor.courier_total', 'packages') or [] %}
  **{{ p.carrier }} · …{{ p.ending }}** — {{ labels.get(p.status, p.status) }} ({{ p.status_source }}){{ ' · înscriere neconfirmată' if p.pending else '' }}

  {% else %}
  Niciun colet afișat.
  {% endfor %}
```

Senzorul `sensor.courier_total` conține lista mascată; ceilalți senzori numără coletele pe stări. Nu există încă senzori individuali, card Orbit sau notificări dedicate.

## Limite și confidențialitate

AWB: 6–40 caractere ASCII, litere, cifre și cratimă, minimum o cifră. Maximum 300 de înregistrări. Cheia este AWB-ul normalizat, nu perechea firmă + AWB. Două firme explicite diferite pentru același număr produc conflict. Un răspuns invalid sau peste limită oprește actualizarea întregului lot. Dezactivarea surselor nu șterge coletele. Pentru izolarea conturilor elimină intrarea înainte de a trece la alt cont. Registrul salvează local AWB-urile complete în `.storage`, nu criptat de componentă. Protejează backupurile, evenimentele IMAP și istoricul acțiunilor HA. Pentru rollback elimină intrarea (șterge registrul), dezinstalează doar componenta și repornește instanța. Nu elimina integrările IMAP/17TRACK.

## Verificare

`python3 -m unittest discover -s tests -v` pentru registru și parser. GitHub Actions folosește Core 2026.12.1 într-un director temporar și date sintetice. Testul nu verifică accesul la conturi reale, livrările, UI-ul Marketplace sau aplicațiile curierilor. Surse Core: [IMAP](https://github.com/home-assistant/core/blob/2026.12.1/homeassistant/components/imap/coordinator.py), [17TRACK](https://github.com/home-assistant/core/blob/2026.12.1/homeassistant/components/seventeentrack/services.py).
