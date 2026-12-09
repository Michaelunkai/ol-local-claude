import { useState } from 'react';
import type { FormEvent } from 'react';
import { addTask, countOpen, filterTasks, removeTask, STARTER_TASKS, toggleTask } from './logic';
import type { Filter, Task } from './logic';

type View = 'tasks' | 'about';

const FILTER_LABELS: Record<Filter, string> = { all: 'All', open: 'Open', done: 'Done' };

export default function App() {
  const [view, setView] = useState<View>('tasks');
  const [tasks, setTasks] = useState<Task[]>(STARTER_TASKS);
  const [filter, setFilter] = useState<Filter>('all');
  const [draft, setDraft] = useState('');

  const visible = filterTasks(tasks, filter);

  function handleAdd(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setTasks((prev) => addTask(prev, draft));
    setDraft('');
  }

  return (
    <div className="app">
      <header>
        <h1>__APP_NAME__</h1>
        <nav aria-label="Main">
          <button type="button" aria-pressed={view === 'tasks'} onClick={() => setView('tasks')}>
            Tasks
          </button>
          <button type="button" aria-pressed={view === 'about'} onClick={() => setView('about')}>
            About
          </button>
        </nav>
      </header>

      {view === 'tasks' ? (
        <main>
          <form onSubmit={handleAdd} className="add-form">
            <label htmlFor="new-task">New task</label>
            <input
              id="new-task"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="What needs doing?"
            />
            <button type="submit">Add task</button>
          </form>

          <div className="filters" role="group" aria-label="Filter tasks">
            {(Object.keys(FILTER_LABELS) as Filter[]).map((f) => (
              <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}>
                {FILTER_LABELS[f]}
              </button>
            ))}
          </div>

          <p className="counter">Open tasks: {countOpen(tasks)}</p>

          {visible.length === 0 ? (
            <p className="empty">Nothing here yet. Add a task above.</p>
          ) : (
            <ul className="task-list">
              {visible.map((t) => (
                <li key={t.id}>
                  <label>
                    <input
                      type="checkbox"
                      checked={t.done}
                      onChange={() => setTasks((prev) => toggleTask(prev, t.id))}
                    />
                    <span className={t.done ? 'done' : undefined}>{t.title}</span>
                  </label>
                  <button type="button" onClick={() => setTasks((prev) => removeTask(prev, t.id))}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
        </main>
      ) : (
        <main>
          <h2>About</h2>
          <p>
            __APP_NAME__ keeps a simple task list. Everything runs in your browser; nothing is sent
            anywhere.
          </p>
        </main>
      )}
    </div>
  );
}
