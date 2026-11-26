import { useId, useState } from "react";
import "./learning.css";

type NotesProps = {scope: string; title: string};

function NoteEditor({scope, title}: NotesProps) {
  const storageKey = "neural-markets:note:" + scope;
  const id = useId();
  const [note, setNote] = useState(() => {
    try {
      return (localStorage.getItem(storageKey) ?? "").slice(0, 12000);
    } catch {
      return "";
    }
  });
  const [saveError, setSaveError] = useState(false);

  function update(value: string) {
    setNote(value);
    try {
      if (value) localStorage.setItem(storageKey, value);
      else localStorage.removeItem(storageKey);
      setSaveError(false);
    } catch {
      setSaveError(true);
    }
  }

  function download() {
    const filename = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "neural-markets";
    const href = URL.createObjectURL(new Blob([title, "\n\n", note, "\n"], {type:"text/plain;charset=utf-8"}));
    const link = document.createElement("a");
    link.href = href;
    link.download = filename + "-notes.txt";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(href), 1000);
  }

  return <details className="notes-panel">
    <summary>Your notes{note.trim() && <span className="notes-dot" aria-label="Has notes"/>}</summary>
    <div className="notes-body">
      <label htmlFor={id}>{title} notes</label>
      <textarea id={id} value={note} onChange={event => update(event.target.value)}
        placeholder="Add a takeaway, question, or assumption…" rows={4} maxLength={12000}/>
      <div className="notes-actions">
        <small role={saveError ? "status" : undefined}>
          {saveError ? "Browser storage is unavailable. Download a copy to keep your notes." : "Saved in this browser."}
        </small>
        <button type="button" disabled={!note.trim()} onClick={download}>Download notes</button>
      </div>
    </div>
  </details>;
}

export function Notes(props: NotesProps) {
  return <NoteEditor key={props.scope} {...props}/>;
}
