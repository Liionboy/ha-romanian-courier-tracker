# Romanian Courier Tracker · independent · 0.3.0-alpha.2

Ramură experimentală independentă, fără agregator. Nu este versiunea beta de pe main. Nu instala peste beta fără backup și nu combina cele două versiuni. Pentru test folosește o instanță separată și un registru nou. Acțiunile de înscriere în agregator nu sunt disponibile pe această ramură. Dezinstalarea intrării șterge registrul local. Pentru revenire restaurează backupul complet.

## Fără cont: Cargus, FAN Courier și GLS (experimental)

Pentru test, extrage `custom_components/romanian_courier_tracker` în directorul `custom_components` al unei instanțe de test Core 2026.12.1, repornește și adaugă Romanian Courier Tracker din Settings → Devices & services. Lasă toate câmpurile libere. În Developer Tools → Actions folosește un AWB propriu, nu un număr de comandă. Înlocuiește exemplul înainte de trimitere.

```yaml
action: romanian_courier_tracker.track_package
data:
  carrier: Cargus
  awb: 'AWB_PROPRIU'
  name: Comandă magazin
```

Valori exacte pentru `carrier`: `Cargus`, `FAN Courier`, `GLS`. Denumirea este opțională, locală, vizibilă în HA. Înregistrarea se salvează înainte de verificare. Numai numărul este transmis curierului ales (la Cargus și GLS în URL, posibil vizibil în jurnalele de rețea). Se folosesc interfețele site-urilor, nu API-uri publice garantate. Respectă condițiile fiecărui furnizor. Fără redirecționări, semnături, adrese, coduri poștale sau încercări de a trece verificările interactive.

- Cel mult 10 colete pe această cale. Verificări secvențiale la înscriere, la reîncărcare și la 30 minute. `romanian_courier_tracker.refresh` actualizează manual (pauză minimă 60s). `delivered`, `returned`, `cancelled` opresc interogările. `romanian_courier_tracker.remove_package` cu `awb` elimină înregistrarea. Pentru a refolosi un număr, elimină-l întâi.
- `sensor.courier_total` → `packages` include ultimele patru caractere, starea, sursa, ultima verificare (`checked`, secunde Unix), eroarea și ultimele 8 schimbări observate local, nu istoricul complet al curierului. Un răspuns ambiguu produce `unknown`. `invalid_format`, `browser_required` sau `rate_limited` suspendă verificările automate; verifică manual pe site și nu încerca din nou înainte de termenul impus de curier. După 429 integrarea blochează și actualizarea manuală cel puțin 30 minute.
- Teste cu identificatori fictivi: [Cargus](https://www.cargus.ro/en/personal/track-your-parcel/) și [GLS](https://gls-group.com/RO/ro/urmarire-colet) au returnat lipsă rezultat; [FAN](https://www.fancourier.ro/awb-tracking) a respins formatul. Răspunsurile pozitive sunt simulate. Nu s-a confirmat o livrare reală. Dacă pagina nu conține un identificator corespunzător, nu se atribuie starea.
- [SAMEDAY](https://sameday.ro/status-colet) și [DPD public](https://services.dpd.ro/tracking/) au cerut verificare în browser (403); nu sunt disponibile prin această acțiune. Conectorul DPD de mai jos este separat.

## Urmărire directă DPD România

Ai nevoie de acces propriu la [API-ul DPD România](https://api.dpd.ro/api/docs/#href-track-req), nu presupune că un cont obișnuit de destinatar funcționează. Introdu utilizatorul și parola API în configurarea integrării, nu în YAML sau în mesaje publice. Home Assistant le stochează în opțiunile intrării; protejează fișierele și backupurile. Reintrodu parola la modificări. Pentru a dezactiva sursa, elimină ambele câmpuri. Înainte de schimbarea contului elimină AWB-urile înscrise pentru a nu le transmite altui cont.

```yaml
action: romanian_courier_tracker.track_dpd
data:
  awb: 'NUMĂRUL_TĂU_DPD'
```

Acțiunea înscrie local AWB-ul înainte de interogare. Se transmit numai numerele înscrise explicit, direct la `https://api.dpd.ro/v1/track`, prin HTTPS fără redirecționări. Maximum 10, la înscriere, la pornire, la fiecare 30 minute și prin `romanian_courier_tracker.refresh`. Inclusiv după o eroare sau livrare, folosește `romanian_courier_tracker.remove_package` cu `awb` pentru oprire. Lipsa unui răspuns valid produce `unknown`. Doar codurile documentate și mapate sunt interpretate. Conturile și expedierile reale nu au fost validate.

## Registru local și e-mail

`romanian_courier_tracker.add_package` cu `awb` și `carrier` salvează doar local. Importul IMAP nu înscrie automat AWB-uri la curieri. Senzorul `sensor.courier_total` expune ultimele patru caractere. AWB-urile complete sunt păstrate local în `.storage`.

Folosește un folder IMAP dedicat, filtrat antispam, cu `text` inclus în evenimentul `imap_content`. Se citesc doar evenimentele viitoare pentru contul și adresele selectate, nu tot istoricul. Câmpul From nu autentifică expeditorul. Nu declanșa acțiuni sensibile pe baza acestor mesaje. Nu se deschid linkuri, nu se salvează corpul mesajului și nu se transmite automat AWB-ul niciunui terț.

Exemplu de mesaj compatibil (sintetic):

```text
SAMEDAY AWB: 00123456789
Status: În curs de livrare
```

Este necesar un singur AWB distinct, explicit etichetat. Statusul este recunoscut pe o linie separată cu `Status:` sau `Stare:` și o valoare exactă precum `În tranzit`, `În curs de livrare`, `Disponibil pentru ridicare`, `Livrat`, `Nelivrat` sau `Returnat`. Nu interpretăm fraze libere. Mesajele trunchiate sau alte formate pot fi ratate. `Livrat` și `Returnat` sunt finale pentru IMAP. Pentru numerele înscrise explicit la DPD se utilizează numai răspunsul DPD.
