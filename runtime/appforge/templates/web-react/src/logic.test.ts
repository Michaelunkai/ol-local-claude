import { describe, expect, it } from 'vitest';
import { addTask, countOpen, filterTasks, removeTask, STARTER_TASKS, toggleTask } from './logic';

describe('task logic', () => {
  it('addTask appends a trimmed task with a new id', () => {
    const next = addTask(STARTER_TASKS, '  Buy milk  ');
    const last = next[next.length - 1];
    expect(last.title).toBe('Buy milk');
    expect(last.done).toBe(false);
    expect(last.id).toBe(4);
  });

  it('addTask ignores blank titles', () => {
    expect(addTask(STARTER_TASKS, '   ')).toBe(STARTER_TASKS);
  });

  it('toggleTask flips the done flag of one task only', () => {
    const next = toggleTask(STARTER_TASKS, 2);
    expect(next.find((t) => t.id === 2)?.done).toBe(true);
    expect(next.find((t) => t.id === 1)?.done).toBe(true);
  });

  it('removeTask drops the task with that id', () => {
    const next = removeTask(STARTER_TASKS, 1);
    expect(next.map((t) => t.id)).toEqual([2, 3]);
  });

  it('filterTasks returns open or done tasks', () => {
    expect(filterTasks(STARTER_TASKS, 'open').length).toBe(2);
    expect(filterTasks(STARTER_TASKS, 'done').length).toBe(1);
    expect(filterTasks(STARTER_TASKS, 'all').length).toBe(3);
  });

  it('countOpen counts unfinished tasks', () => {
    expect(countOpen(STARTER_TASKS)).toBe(2);
  });
});
