import { useId, useRef, useState } from "react";
import { lessons } from "./learning";
import { checkpoints } from "./learnCheckpoints";
import { Notes } from "./Notes";
import "./learning.css";

const groups = Object.entries(lessons);
const allLessons = groups.flatMap(([, items]) => items);
const titles = new Set(allLessons.map(([title]) => title));
const progressKey = "neural-markets:learning-progress";

function loadProgress() {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(progressKey) ?? "[]");
    return new Set<string>(Array.isArray(saved) ? saved.filter(
      (title): title is string => typeof title === "string" && titles.has(title)
    ) : []);
  } catch {
    return new Set<string>();
  }
}

function Recall({title, onPass}: {title: string; onPass: () => void}) {
  const [selected, setSelected] = useState<number>();
  const questionId = useId();
  const checkpoint = checkpoints[title];
  if (!checkpoint) return null;
  const passed = selected === checkpoint.correct;
  return <aside className="lesson-recall" aria-labelledby={questionId}>
    <h3>Check your understanding</h3>
    <p id={questionId}>{checkpoint.question}</p>
    <div className="recall-answers">
      {checkpoint.answers.map((answer, index) => <button key={answer} type="button"
        aria-pressed={selected === index} data-result={selected === index ? (passed ? "correct" : "incorrect") : undefined}
        onClick={() => {
          setSelected(index);
          if (index === checkpoint.correct) onPass();
        }}>{answer}</button>)}
    </div>
    {selected !== undefined && <p className="recall-feedback" role="status">
      {passed ? checkpoint.explanation : "Try the other answer, or review the lesson above."}
    </p>}
  </aside>;
}

export function LearnPage() {
  const [completed, setCompleted] = useState(loadProgress);
  const [activeTitle, setActiveTitle] = useState(() =>
    (allLessons.find(([title]) => !completed.has(title)) ?? allLessons[0])[0]);
  const heading = useRef<HTMLHeadingElement>(null);
  const [category, items] = groups.find(([, entries]) => entries.some(([title]) => title === activeTitle)) ?? groups[0];
  const [title, paragraphs, sourceTitle, source] = items.find(([itemTitle]) => itemTitle === activeTitle) ?? items[0];
  const next = allLessons[allLessons.findIndex(([itemTitle]) => itemTitle === title) + 1];
  const isComplete = completed.has(title);

  function markComplete(complete: boolean) {
    const updated = new Set(completed);
    if (complete) updated.add(title);
    else updated.delete(title);
    setCompleted(updated);
    try {
      localStorage.setItem(progressKey, JSON.stringify([...updated]));
    } catch {
      // The lesson remains usable when browser storage is unavailable.
    }
  }

  function choose(nextTitle: string, focusHeading = false) {
    setActiveTitle(nextTitle);
    if (focusHeading) window.requestAnimationFrame(() => heading.current?.focus());
  }

  return <section className="learning-page" aria-label="Financial learning">
    <header className="learning-intro panel">
      <div>
        <h1>Learn</h1>
        <p>Build practical skills in personal finance, investing, and Indian taxes. Pick a lesson, test what you remember, and save your takeaways.</p>
      </div>
      <div className="learning-progress">
        <strong>{completed.size} of {allLessons.length} lessons completed</strong>
        <progress aria-label="Lessons completed" max={allLessons.length} value={completed.size}/>
      </div>
    </header>
    <div className="learning-paths" role="group" aria-label="Learning topics">
      {groups.map(([group, entries]) => {
        const count = entries.filter(([itemTitle]) => completed.has(itemTitle)).length;
        return <button key={group} type="button" aria-pressed={group === category}
          className="learning-path" onClick={() => {
            if (group !== category) choose((entries.find(([itemTitle]) => !completed.has(itemTitle)) ?? entries[0])[0]);
          }}>
          <strong>{group}</strong>
          <small>{count} of {entries.length} complete</small>
        </button>;
      })}
    </div>
    <div className="learning-workspace">
      <section className="panel learning-outline" aria-label={category + " lessons"}>
        <h2>{category}</h2>
        <ul>
          {items.map(([itemTitle]) => <li key={itemTitle}>
            <button type="button" aria-current={itemTitle === title ? "true" : undefined}
              onClick={() => choose(itemTitle, true)}>
              <span>{itemTitle}</span>
              {completed.has(itemTitle) && <span className="lesson-check" aria-label="Completed">✓</span>}
            </button>
          </li>)}
        </ul>
      </section>
      <article className="panel lesson-sheet" key={title}>
        <h2 tabIndex={-1} ref={heading}>{title}</h2>
        <div className="lesson-text">
          {paragraphs.map(paragraph => <p key={paragraph}>{paragraph}</p>)}
          <a href={source} target="_blank" rel="noreferrer">{sourceTitle}</a>
        </div>
        <Recall title={title} onPass={() => markComplete(true)}/>
        <Notes scope={"learn:" + title} title={title}/>
        <div className="lesson-actions">
          <button type="button" aria-pressed={isComplete} onClick={() => markComplete(!isComplete)}>
            {isComplete ? "Completed ✓" : "Mark complete"}
          </button>
          {next && <button type="button" className="primary" onClick={() => choose(next[0], true)}>Next lesson <span aria-hidden="true">→</span></button>}
        </div>
      </article>
    </div>
  </section>;
}
