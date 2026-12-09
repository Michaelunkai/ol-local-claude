package main

import (
	"errors"
	"path/filepath"
	"testing"
)

func TestStoreAdd(t *testing.T) {
	tests := []struct {
		name     string
		texts    []string
		wantIDs  []int
		wantErr  bool
		wantText string
	}{
		{name: "two tasks get ids 1 and 2", texts: []string{"a", "b"}, wantIDs: []int{1, 2}},
		{name: "text is trimmed", texts: []string{"  milk  "}, wantIDs: []int{1}, wantText: "milk"},
		{name: "blank text is rejected", texts: []string{"   "}, wantErr: true},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			s := &Store{NextID: 1}
			var ids []int
			var last Item
			var gotErr bool
			for _, txt := range tc.texts {
				it, err := s.Add(txt)
				if err != nil {
					gotErr = true
					break
				}
				ids = append(ids, it.ID)
				last = it
			}
			if gotErr != tc.wantErr {
				t.Fatalf("error = %v, want error %v", gotErr, tc.wantErr)
			}
			if !tc.wantErr && len(ids) != len(tc.wantIDs) {
				t.Fatalf("ids = %v, want %v", ids, tc.wantIDs)
			}
			for i := range ids {
				if ids[i] != tc.wantIDs[i] {
					t.Fatalf("ids = %v, want %v", ids, tc.wantIDs)
				}
			}
			if tc.wantText != "" && last.Text != tc.wantText {
				t.Fatalf("text = %q, want %q", last.Text, tc.wantText)
			}
		})
	}
}

func TestStoreDone(t *testing.T) {
	tests := []struct {
		name    string
		id      int
		wantErr error
	}{
		{name: "existing id is marked done", id: 1},
		{name: "unknown id is not found", id: 42, wantErr: ErrNotFound},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			s := &Store{NextID: 2, Items: []Item{{ID: 1, Text: "milk"}}}
			err := s.Done(tc.id)
			if tc.wantErr != nil {
				if !errors.Is(err, tc.wantErr) {
					t.Fatalf("err = %v, want %v", err, tc.wantErr)
				}
				return
			}
			if err != nil {
				t.Fatalf("unexpected error: %v", err)
			}
			if !s.Items[0].Done {
				t.Fatal("task 1 should be done")
			}
		})
	}
}

func TestStoreListFiltersDone(t *testing.T) {
	s := &Store{NextID: 3, Items: []Item{{ID: 1, Text: "a"}, {ID: 2, Text: "b", Done: true}}}
	if got := len(s.List(false)); got != 1 {
		t.Fatalf("open tasks = %d, want 1", got)
	}
	if got := len(s.List(true)); got != 2 {
		t.Fatalf("all tasks = %d, want 2", got)
	}
}

func TestStoreSaveLoadRoundTrip(t *testing.T) {
	path := filepath.Join(t.TempDir(), "nested", "tasks.json")
	s := &Store{NextID: 1}
	if _, err := s.Add("buy milk"); err != nil {
		t.Fatal(err)
	}
	if err := s.Done(1); err != nil {
		t.Fatal(err)
	}
	if err := s.Save(path); err != nil {
		t.Fatalf("save: %v", err)
	}
	got, err := LoadStore(path)
	if err != nil {
		t.Fatalf("load: %v", err)
	}
	if got.NextID != 2 || len(got.Items) != 1 || !got.Items[0].Done || got.Items[0].Text != "buy milk" {
		t.Fatalf("round trip lost data: %+v", got)
	}
}
