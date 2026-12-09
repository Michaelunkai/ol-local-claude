import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import App from './App';

afterEach(() => cleanup());

describe('App', () => {
  it('shows the app title and starter tasks as visible text', () => {
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: '__APP_NAME__' })).toBeTruthy();
    expect(screen.getByText('Add your first task')).toBeTruthy();
    expect(screen.getByText('Open tasks: 2')).toBeTruthy();
  });

  it('adds a typed task to the list', () => {
    render(<App />);
    fireEvent.change(screen.getByLabelText('New task'), { target: { value: 'Buy milk' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add task' }));
    expect(screen.getByText('Buy milk')).toBeTruthy();
    expect(screen.getByText('Open tasks: 3')).toBeTruthy();
  });
});
