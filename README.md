# Romanian Courier Tracker · independent · 0.3.0-alpha.1

Ramură experimentală independentă, fără agregator. Nu este versiunea beta de pe main. Nu instala peste beta fără backup și nu combina cele două versiuni. Pentru test folosește o instanță separată și un registru nou. Acțiunile de înscriere în agregator nu sunt disponibile pe această ramură. Dezinstalarea intrării șterge registrul local. Pentru revenire restaurează backupul complet.

## Urmărire directă DPD România

Ai nevoie de acces propriu la [API-ul DPD România](https://api.dpd.ro/api/docs/#href-track-req), nu presupune că un cont obișnuit de destinatar funcționează. Introdu utilizatorul și parola API în configurarea integrării, nu în YAML sau în mesaje publice. Home Assistant le stochează în opțiunile intrării; protejează fișierele și backupurile. Reintrodu parola la modificări. Pentru a dezactiva sursa, elimină ambele câmpuri. Înainte de schimbarea contului elimină AWB-urile înscrise pentru a nu le transmite altui cont.

```yaml
action: romanian_courier_tracker.track_dpd
data:
  awb: 'NUMĂRUL_TĂU_DPD'
```

Acțiunea înscrie local AWB-ul înainte de interogare. Se transmit numai numerele înscrise explicit, direct la `https://api.dpd.ro/v1/track`, prin HTTPS fără redirecționări. Maximum 10, la înscriere, la pornire, la fiecare 30 minute și prin `romanian_courier_tracker.refresh`. Inclusiv după o eroare sau livrare, folosește `romanian_courier_tracker.remove_package` cu `awb` pentru oprire. Lipsa unui răspuns valid produce `unknown`. Doar codurile documentate și mapate sunt interpretate. Conturile și expedierile reale nu au fost validate.

## Registru local și e-mail

`romanian_courier_tracker.add_package` cu `awb` și `carrier` salvează doar local. FAN Courier, GLS, Cargus și SAMEDAY sunt momentan etichete și surse posibile prin e-mail, nu conectori automați de AWB. Importul IMAP nu înscrie AWB-uri la DPD. Senzorul `sensor.courier_total` expune ultimele patru caractere. AWB-urile complete sunt păstrate local în `.storage`.

Folosește un folder IMAP dedicat, filtrat antispam, cu `text` inclus în evenimentul `imap_content`. Se citesc doar evenimentele viitoare pentru contul și adresele selectate, nu tot istoricul. Câmpul From nu autentifică expeditorul. Nu declanșa acțiuni sensibile pe baza acestor mesaje. Nu se deschid linkuri, nu se salvează corpul mesajului și nu se transmite automat AWB-ul către 17TRACK.

Exemplu de mesaj compatibil (sintetic):

```text
SAMEDAY AWB: 00123456789
Status: În curs de livrare
```

Este necesar un singur AWB distinct, explicit etichetat. Statusul este recunoscut pe o linie separată cu `Status:` sau `Stare:` și o valoare exactă precum `În tranzit`, `În curs de livrare`, `Disponibil pentru ridicare`, `Livrat`, `Nelivrat` sau `Returnat`. Nu interpretăm fraze libere. Mesajele trunchiate sau alte formate pot fi ratate. `Livrat` și `Returnat` sunt finale pentru IMAP. Pentru numerele înscrise explicit la DPD se utilizează numai răspunsul DPD.
