package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// ErrNotFound is returned when a task id does not exist in the store.
var ErrNotFound = errors.New("no task with that id")

// Item is one task in the list.
type Item struct {
	ID   int    `json:"id"`
	Text string `json:"text"`
	Done bool   `json:"done"`
}

// Store holds all tasks. It is pure data logic; file access lives in LoadStore/Save.
type Store struct {
	NextID int    `json:"next_id"`
	Items  []Item `json:"items"`
}

// Add appends a new open task. Text is trimmed; empty text is an error.
func (s *Store) Add(text string) (Item, error) {
	text = strings.TrimSpace(text)
	if text == "" {
		return Item{}, errors.New("task text is empty")
	}
	if s.NextID < 1 {
		s.NextID = 1
	}
	it := Item{ID: s.NextID, Text: text}
	s.NextID++
	s.Items = append(s.Items, it)
	return it, nil
}

// List returns open tasks, or every task when includeDone is true.
func (s *Store) List(includeDone bool) []Item {
	var out []Item
	for _, it := range s.Items {
		if includeDone || !it.Done {
			out = append(out, it)
		}
	}
	return out
}

// Done marks task id as finished. Marking an already done task is not an error.
func (s *Store) Done(id int) error {
	for i := range s.Items {
		if s.Items[i].ID == id {
			s.Items[i].Done = true
			return nil
		}
	}
	return fmt.Errorf("%w: %d", ErrNotFound, id)
}

// FormatItem renders one task line, e.g. "[ ] #2 buy milk".
func FormatItem(it Item) string {
	mark := " "
	if it.Done {
		mark = "x"
	}
	return fmt.Sprintf("[%s] #%d %s", mark, it.ID, it.Text)
}

// LoadStore reads the JSON file at path. A missing file gives an empty store.
func LoadStore(path string) (*Store, error) {
	data, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return &Store{NextID: 1}, nil
	}
	if err != nil {
		return nil, err
	}
	var s Store
	if err := json.Unmarshal(data, &s); err != nil {
		return nil, fmt.Errorf("data file %s is corrupt: %w", path, err)
	}
	if s.NextID < 1 {
		s.NextID = 1
	}
	return &s, nil
}

// Save writes the store to path atomically (temp file, then rename).
func (s *Store) Save(path string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	data, err := json.MarshalIndent(s, "", "  ")
	if err != nil {
		return err
	}
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, data, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}
