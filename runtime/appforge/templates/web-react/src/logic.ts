// Pure logic: no React, no DOM. Unit tested in logic.test.ts.

export type Task = { id: number; title: string; done: boolean };
export type Filter = 'all' | 'open' | 'done';

export const STARTER_TASKS: Task[] = [
  { id: 1, title: 'Read the project README', done: true },
  { id: 2, title: 'Add your first task', done: false },
  { id: 3, title: 'Try the filter buttons', done: false },
];

/** Returns a new list with the trimmed title appended. Blank titles are ignored. */
export function addTask(tasks: Task[], title: string): Task[] {
  const clean = title.trim();
  if (clean === '') return tasks;
  const nextId = tasks.reduce((max, t) => Math.max(max, t.id), 0) + 1;
  return [...tasks, { id: nextId, title: clean, done: false }];
}

export function toggleTask(tasks: Task[], id: number): Task[] {
  return tasks.map((t) => (t.id === id ? { ...t, done: !t.done } : t));
}

export function removeTask(tasks: Task[], id: number): Task[] {
  return tasks.filter((t) => t.id !== id);
}

export function filterTasks(tasks: Task[], filter: Filter): Task[] {
  if (filter === 'open') return tasks.filter((t) => !t.done);
  if (filter === 'done') return tasks.filter((t) => t.done);
  return tasks;
}

export function countOpen(tasks: Task[]): number {
  return tasks.filter((t) => !t.done).length;
}
