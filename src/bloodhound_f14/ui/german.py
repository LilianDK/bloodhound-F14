"""German texts of the UI: the English text in the code -> its German version.

{name} is replaced by a value. A test checks that every text of the UI has a German version."""

from bloodhound_f14.protocol import TEMPLATE

GERMAN = {
    # Frame
    "View": "Ansicht",
    "Timeline": "Zeitachse",
    "New meeting": "Neue Besprechung",
    "Documents": "Dokumente",
    "Send to docsi": "An docsi senden",
    "Projects": "Projekte",
    "Project": "Projekt",
    "No project": "Kein Projekt",
    "Dark mode": "Dunkler Modus",
    "THIS IS A PROTOTYPE AND NOT A FULL APPLICATION. WE ARE CURRENTLY RUNNING USER-CENTRED TESTS.": (
        "DIES IST EIN PROTOTYP UND KEINE VOLLWERTIGE ANWENDUNG. "
        "GEGENWÄRTIG FÜHREN WIR GERADE NUTZERZENTRIERTE TESTS DURCH."
    ),
    (
        "bloodhound helps you keep track of meeting results. It reads meeting minutes and finds what was "
        "decided, assumed, risked, required, assigned and left open. It sorts the results into topics and shows "
        "how each topic develops over time, with contradictions and repeated discussions highlighted. "
        "The analysis is done by the language model {model}, which runs locally via {backend} ({host}), not with a "
        "cloud AI service. bloodhound is a prototype. Features and stored data may still change, so long-term "
        "stable operation is not guaranteed. The application runs on our internal infrastructure and is therefore "
        "subject to the same information security approvals as our other internal applications. There is no "
        "connection to a public cloud, such as Copilot."
    ): (
        "bloodhound hilft, den Überblick über die Ergebnisse von Besprechungen zu behalten. Es liest Protokolle und "
        "findet, was entschieden, angenommen, als Risiko genannt, gefordert, vergeben und offen gelassen wurde. Es "
        "ordnet die Ergebnisse nach Themen und zeigt, wie sich jedes Thema entwickelt. Widersprüche und wiederholte "
        "Diskussionen sind hervorgehoben. Die Auswertung übernimmt das Sprachmodell {model}, das lokal über {backend} "
        "({host}) läuft, kein KI-Dienst in der Cloud. bloodhound ist ein Prototyp. Funktionen und gespeicherte Daten "
        "können sich noch ändern, ein dauerhaft stabiler Betrieb ist nicht zugesichert. Die Anwendung läuft auf unserer "
        "internen Infrastruktur und unterliegt damit denselben Freigaben der Informationssicherheit wie unsere anderen "
        "internen Anwendungen. Es gibt keine Verbindung zu einer öffentlichen Cloud, etwa Copilot."
    ),
    # Types of results and findings
    "Decision": "Entscheidung",
    "Assumption": "Annahme",
    "Risk": "Risiko",
    "Requirement": "Anforderung",
    "Action item": "Aufgabe",
    "Issue": "Offener Punkt",
    "conflict": "Widerspruch",
    "repeat": "Wiederholung",
    "relation": "Zusammenhang",
    "Conflict": "Widerspruch",
    # Timeline
    "Timeline configuration": "Zeitachse einstellen",
    "No meetings to show.": "Keine Besprechungen vorhanden.",
    "Result types": "Arten von Ergebnissen",
    "No results of the selected types.": "Keine Ergebnisse der gewählten Arten.",
    "Topic selection:": "Themen:",
    "Select at least one topic.": "Bitte mindestens ein Thema wählen.",
    "No meetings for the selected topics.": "Keine Besprechungen zu den gewählten Themen.",
    "Expand all": "Alle aufklappen",
    "Collapse all": "Alle zuklappen",
    "Expand": "Aufklappen",
    "Collapse": "Zuklappen",
    (
        "Click a month on the axis to open or close it. Click a result for its source, a curve for "
        "the explanation."
    ): (
        "Ein Klick auf einen Monat an der Achse klappt ihn auf oder zu. Ein Klick auf ein Ergebnis zeigt die Quelle, "
        "ein Klick auf eine Kurve die Erklärung."
    ),
    "Source": "Quelle",
    "CW": "KW",
    "in conflict": "im Widerspruch",
    "meeting": "Besprechung",
    "meetings": "Besprechungen",
    "result": "Ergebnis",
    "results": "Ergebnisse",
    "click for details": "Klick zeigt Details",
    "Close": "Schließen",
    "No source passage recorded.": "Keine Textstelle gespeichert.",
    "Explanation by the LLM": "Erklärung des Sprachmodells",
    "No explanation given.": "Keine Erklärung vorhanden.",
    "January": "Januar",
    "February": "Februar",
    "March": "März",
    "April": "April",
    "May": "Mai",
    "June": "Juni",
    "July": "Juli",
    "August": "August",
    "September": "September",
    "October": "Oktober",
    "November": "November",
    "December": "Dezember",
    # Findings
    "Meeting date": "Datum",
    "Meeting": "Besprechung",
    "Topic": "Thema",
    "Type": "Art",
    "Text": "Text",
    "**{n} inconsistencies found**": "**{n} Widersprüche gefunden**",
    "No inconsistencies found.": "Keine Widersprüche gefunden.",
    "🔗 {n} relations between topics": "🔗 {n} Zusammenhänge zwischen Themen",
    "{n} repeated discussions": "{n} wiederholte Diskussionen",
    # New meeting
    "New meeting protocol": "Neues Protokoll",
    (
        "Write the protocol and save it. It is stored like an uploaded document, the LLM sorts "
        "it into topics and result types and checks it against the timeline for conflicts. "
        "It goes to the project: {project}."
    ): (
        "Protokoll schreiben und speichern. Es wird wie ein hochgeladenes Dokument abgelegt. Das Sprachmodell ordnet "
        "es nach Themen und Arten von Ergebnissen und sucht Widersprüche zur Zeitachse. Es gehört zum Projekt: "
        "{project}."
    ),
    "Title": "Titel",
    "e.g. Architecture sync": "z. B. Abstimmung Architektur",
    "Date": "Datum",
    "Participants": "Teilnehmende",
    "Protocol": "Protokoll",
    TEMPLATE: """## Agenda
- 

## Diskussion
- 

## Entscheidungen
- 

## Annahmen
- 

## Risiken
- 

## Anforderungen
- 

## Aufgaben
- Wer macht was bis wann

## Offene Punkte
- 
""",
    "💾 Save and analyze": "💾 Speichern und auswerten",
    "Please enter a title.": "Bitte einen Titel eintragen.",
    "Saved and analyzed **{name}**: {n} results extracted.": "**{name}** gespeichert und ausgewertet: {n} Ergebnisse gefunden.",
    "No conflicts or repeats with earlier meetings found.": "Keine Widersprüche oder Wiederholungen zu früheren Besprechungen gefunden.",
    # Documents
    "Processed documents": "Ausgewertete Dokumente",
    "Project: {project}. Uploads go to this project.": "Projekt: {project}. Hochgeladene Dokumente gehören zu diesem Projekt.",
    "Document name": "Name des Dokuments",
    "Topics": "Themen",
    "Situation": "Ausgangslage",
    "Complication": "Problem",
    "Solution": "Lösung",
    "Open the original": "Original öffnen",
    "Processing {n} file(s) with the LLM ...": "{n} Datei(en) werden vom Sprachmodell ausgewertet ...",
    "Not saved: {reason}": "Nicht gespeichert: {reason}",
    "Saved {names}, but the API at {url} did not answer ({error}). Run POST /confluence/process once it is up.": (
        "{names} gespeichert, aber die API unter {url} hat nicht geantwortet ({error}). "
        "Bitte POST /confluence/process aufrufen, sobald sie läuft."
    ),
    "⬆️ Upload documents": "⬆️ Dokumente hochladen",
    "Confluence HTML exports": "HTML-Exporte aus Confluence",
    "Upload and process": "Hochladen und auswerten",
    "Processed {files} file(s), {findings} findings after the new analysis.": (
        "{files} Datei(en) ausgewertet, {findings} Befunde nach der neuen Auswertung."
    ),
    "Original document": "Originaldokument",
    "No original stored for this document.": "Zu diesem Dokument ist kein Original gespeichert.",
    "Download": "Herunterladen",
    "Delete document": "Dokument löschen",
    (
        "Delete **{name}**? The original, its entry in the list and all of its results on "
        "the timeline are removed. This cannot be undone."
    ): (
        "**{name}** löschen? Das Original, der Eintrag in der Liste und alle Ergebnisse auf der Zeitachse werden "
        "entfernt. Das lässt sich nicht rückgängig machen."
    ),
    "Delete": "Löschen",
    "🗑 Delete": "🗑 Löschen",
    "Cancel": "Abbrechen",
    "Not deleted: the API at {url} did not answer ({error}).": "Nicht gelöscht: Die API unter {url} hat nicht geantwortet ({error}).",
    "Deleted {name}: {items} results and {findings} findings removed.": "{name} gelöscht: {items} Ergebnisse und {findings} Befunde entfernt.",
    "No documents processed yet.": "Noch keine Dokumente ausgewertet.",
    (
        "The model could not read about {percent} % of {name}. Results may be missing. "
        "Split the document or raise LLM_CONTEXT, then upload it again."
    ): (
        "Das Sprachmodell konnte etwa {percent} % von {name} nicht lesen. Es können Ergebnisse fehlen. "
        "Bitte das Dokument teilen oder LLM_CONTEXT erhöhen und es dann erneut hochladen."
    ),
    "{n} documents. Click a name to open the original.": "{n} Dokumente. Ein Klick auf den Namen öffnet das Original.",
    "Manage a document": "Dokument verwalten",
    "Document": "Dokument",
    "Open": "Öffnen",
    # Send to docsi
    "Send results to docsi": "Ergebnisse an docsi senden",
    (
        "Choose the results of a meeting that belong in the documentation. They arrive in the "
        "inbox of the docsi project, where a person decides about each one. Nothing is sent "
        "automatically. Action items stay in bloodhound."
    ): (
        "Wählen Sie die Ergebnisse einer Besprechung, die in die Dokumentation gehören. Sie kommen im Eingang des "
        "docsi-Projekts an, dort entscheidet ein Mensch über jedes einzelne. Nichts wird automatisch gesendet. "
        "Aufgaben bleiben in bloodhound."
    ),
    "The API at {url} did not answer ({error}).": "Die API unter {url} hat nicht geantwortet ({error}).",
    "docsi is not connected. Set DOCSI_URL and DOCSI_API_KEY for the API.": (
        "docsi ist nicht verbunden. Bitte DOCSI_URL und DOCSI_API_KEY für die API setzen."
    ),
    "You can still choose results and send them again later.": "Sie können trotzdem Ergebnisse wählen und später erneut senden.",
    '{project} is not linked to a docsi project yet. Choose one in the view "Projects".': (
        "{project} ist noch mit keinem docsi-Projekt verknüpft. Bitte in der Ansicht „Projekte“ eines wählen."
    ),
    (
        "The key is not valid for the docsi project {project}. Allow it in the inbox "
        'of that project, or choose another one in the view "Projects".'
    ): (
        "Der Schlüssel gilt nicht für das docsi-Projekt {project}. Bitte im Eingang dieses Projekts erlauben oder in der "
        "Ansicht „Projekte“ ein anderes wählen."
    ),
    "No meetings yet.": "Noch keine Besprechungen.",
    "The key is not valid for any docsi project yet.": "Der Schlüssel gilt noch für kein docsi-Projekt.",
    "Not sent: the API at {url} did not accept the request ({error}).": "Nicht gesendet: Die API unter {url} hat die Anfrage nicht angenommen ({error}).",
    "Sent {n} result(s) to {project}.": "{n} Ergebnis(se) an {project} gesendet.",
    "**Not transferred yet:** {n} result(s) of {meeting} for {project}. {error}.": (
        "**Noch nicht übertragen:** {n} Ergebnis(se) aus {meeting} für {project}. {error}."
    ),
    "Retry": "Erneut senden",
    "docsi project": "docsi-Projekt",
    'Set in the view "Projects".': "In der Ansicht „Projekte“ festgelegt.",
    "This meeting has no results that can be sent.": "Diese Besprechung hat keine Ergebnisse, die sich senden lassen.",
    "Send to docsi ({n})": "An docsi senden ({n})",
    "Sent": "Gesendet",
    "Not transferred yet": "Noch nicht übertragen",
    # Projects
    (
        "Each project has its own documents, timeline and findings. Results of different "
        "projects are never compared. Link a project to a docsi project to send its results "
        "there."
    ): (
        "Jedes Projekt hat eigene Dokumente, eine eigene Zeitachse und eigene Befunde. Ergebnisse verschiedener Projekte "
        "werden nie verglichen. Verknüpfen Sie ein Projekt mit einem docsi-Projekt, um die Ergebnisse dorthin zu senden."
    ),
    "The docsi projects shown are the last known ones.": "Gezeigt werden die zuletzt bekannten docsi-Projekte.",
    "the API at {url} did not answer ({error})": "Die API unter {url} hat nicht geantwortet ({error})",
    "Not linked": "Nicht verknüpft",
    "New project": "Neues Projekt",
    "e.g. Web shop": "z. B. Webshop",
    "Create": "Anlegen",
    "Created {project}.": "{project} angelegt.",
    "not linked to docsi": "nicht mit docsi verknüpft",
    "{n} document(s)": "{n} Dokument(e)",
    "Name": "Name",
    "Save": "Speichern",
    "Saved {project}.": "{project} gespeichert.",
    "Analyze again": "Neu auswerten",
    "Analyzed {project}.": "{project} ausgewertet.",
    "Delete project": "Projekt löschen",
    'Delete **{project}**? Its {n} document(s) and their results stay in bloodhound, under "{no_project}".': (
        "**{project}** löschen? {n} Dokument(e) samt Ergebnissen bleiben in bloodhound, unter „{no_project}“."
    ),
    "Deleted {project}.": "{project} gelöscht.",
    "Looking for conflicts and repeats with the LLM ...": "Das Sprachmodell sucht Widersprüche und Wiederholungen ...",
    'The analysis did not finish ({error}), so conflicts may be missing. Use "Analyze again" once the LLM is available.': (
        "Die Auswertung wurde nicht fertig ({error}), es können Widersprüche fehlen. Bitte „Neu auswerten“ klicken, "
        "sobald das Sprachmodell erreichbar ist."
    ),
    "Assign documents": "Dokumente zuordnen",
    "From": "Von",
    "To": "Nach",
    "Move ({n})": "Verschieben ({n})",
    "Moved {n} document(s) to {project}.": "{n} Dokument(e) nach {project} verschoben.",
    # Protocols in both languages
    (
        "Write in English here. The LLM also translates the protocol into German for reading, "
        "see Documents. Switch the language first if you want to write in German."
    ): (
        "Schreiben Sie hier auf Deutsch. Das Sprachmodell übersetzt das Protokoll zum Lesen auch ins Englische, "
        "siehe Dokumente. Wenn Sie auf Englisch schreiben möchten, schalten Sie zuerst die Sprache um."
    ),
    "Translation pending: {n} text(s)": "Übersetzung ausstehend: {n} Text(e)",
    "**Translation**": "**Übersetzung**",
    "**Original**": "**Original**",
    "Translations": "Übersetzungen",
    "{direction}, {time}, model {model}, prompt version {version}": "{direction}, {time}, Modell {model}, Version der Anweisung {version}",
    # Messages of the API
    "{name} was not written in bloodhound": "{name} wurde nicht in bloodhound geschrieben",
    "docsi is not reachable ({error})": "docsi ist nicht erreichbar ({error})",
    "docsi refused the key (missing, blocked or not valid for this project)": (
        "docsi hat den Schlüssel abgelehnt (fehlt, gesperrt oder gilt nicht für dieses Projekt)"
    ),
    "docsi does not accept results for this project with this key": "docsi nimmt für dieses Projekt mit diesem Schlüssel keine Ergebnisse an",
    "docsi answered with status {status}": "docsi hat mit Status {status} geantwortet",
    "docsi is not configured (DOCSI_URL)": "docsi ist nicht eingerichtet (DOCSI_URL)",
    "{project} is not linked to this docsi project": "{project} ist nicht mit diesem docsi-Projekt verknüpft",
    "Unknown docsi project": "Unbekanntes docsi-Projekt",
    "Choose existing results of one meeting (no action items)": "Bitte vorhandene Ergebnisse einer Besprechung wählen (keine Aufgaben)",
    "Choose at most {n} results at once": "Bitte höchstens {n} Ergebnisse auf einmal wählen",
    "Only .html/.htm files are supported": "Möglich sind nur Dateien mit .html oder .htm",
    "{name}: only {types} is supported": "{name}: möglich ist nur {types}",
    "No original stored for {name}": "Kein Original zu {name} gespeichert",
    "Unknown document: {name}": "Unbekanntes Dokument: {name}",
    "This project does not exist": "Dieses Projekt gibt es nicht",
    "Please enter a name for the project": "Bitte einen Namen für das Projekt eintragen",
    "The name can have at most {n} characters": "Der Name darf höchstens {n} Zeichen haben",
    "There is already a project called {name}": "Es gibt schon ein Projekt mit dem Namen {name}",
    "{name} already exists in {project}. Move it to the project or rename the file.": (
        "{name} gibt es schon in {project}. Bitte dem Projekt zuordnen oder die Datei umbenennen."
    ),
}
