# Instagram-Bot @altersvorsorge.klar

Postet ohne Drittanbieter-Abo: GitHub Actions (kostenlos, öffentliches Repo) ruft direkt die offizielle Instagram Graph API auf.

- **Queue:** `instagram/queue.json` – Reihenfolge = Postreihenfolge. Gepostet wird nur, was `status: "offen"` und `faktencheck: "freigegeben"` hat.
- **Takt:** täglich ab 18:41 Uhr (Berlin) genau ein Feed-Post. Abends wird alle 30 Minuten geprüft, damit ein ausgelassener GitHub-Lauf nichts kostet.
- **Doppel-Post-Schutz:** Steht dieselbe Caption schon auf Instagram, wird nur der Status nachgetragen.
- **Prüfungen vor jedem Post:** Bild abrufbar, Caption ≤ 2.200 Zeichen, ≤ 30 Hashtags, keine Links.
- **Alarm:** Schlägt ein Lauf fehl, legt der Bot ein GitHub-Issue „Instagram-Bot: Posten fehlgeschlagen“ an – GitHub schickt dir dazu eine E-Mail. Läuft es wieder, schließt er das Issue selbst. Bei weniger als 3 offenen Einträgen kommt „Nachschub nötig“.
- **Morgens 7:23 Uhr:** Gesundheitscheck (Token gültig, Konto erreichbar).

## Einmalige Einrichtung (ca. 15 Minuten, nur du)

Der Token ist ein Passwort – nur du trägst ihn ein, nie in einen Chat.

1. **Token besorgen** – am besten einer, der nie abläuft:
   1. Meta Business Suite → Einstellungen → *Nutzer → Systemnutzer* → „Hinzufügen“ (Rolle Admin).
   2. Dem Systemnutzer als Assets zuweisen: Facebook-Seite, mit der @altersvorsorge.klar verknüpft ist, das Instagram-Konto und deine Meta-App (falls noch keine App: developers.facebook.com → „App erstellen“ → Typ *Business*, kostenlos).
   3. „Token generieren“ → App wählen → Ablauf **Nie** → Berechtigungen `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`.
   - Alternativ geht der vorhandene Token aus deinem Ordner `instagram-mcp` (`.env.altersvorsorge`). Läuft er ab, meldet der Bot das per Issue.
2. **Secrets eintragen:** GitHub → Repo *tenhovebram-web/Claude* → *Settings → Secrets and variables → Actions → New repository secret*:
   - `IG_USER_ID` = `17841480874092598`
   - `IG_ACCESS_TOKEN` = der Token aus Schritt 1
3. **Testen:** Tab *Actions* → „Instagram-Autopost @altersvorsorge.klar“ → *Run workflow* → Modus `health`. Grün = fertig. Ab dann postet der Bot jeden Abend.

Optional unter *Variables*: `POST_TIME` (Standard `18:41`), `GRAPH_VERSION` (Standard `v23.0`), `GRAPH_HOST` (`graph.facebook.com` oder `graph.instagram.com`, sonst automatisch).

## Von Hand

- Sofort posten: *Run workflow* → Modus `now` (höchstens einer pro Tag).
- Nur prüfen: Modus `check` (Queue und Bilder) oder `health` (Token).
- Lokal: `python instagram/post.py --check`
