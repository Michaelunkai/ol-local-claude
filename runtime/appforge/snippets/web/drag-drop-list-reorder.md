# HTML5 drag and drop list reordering

## When to use
A web list (tasks, playlist) where the user drags rows to reorder them. Works with mouse; keyboard users get Alt+Up/Down (see the keyboard shortcuts recipe).

## Files to change
- `reorder.mjs` (new) - paste the code below.
- `app.js` - call `enableReorder(document.querySelector("#item-list"), onReorder)`.

## Code
```javascript
// reorder.mjs - HTML5 drag-and-drop for a <ul> whose <li> children carry data-id.
export function moveItem(ids, fromId, toId) {
  const from = ids.indexOf(fromId);
  const to = ids.indexOf(toId);
  if (from < 0 || to < 0 || from === to) return ids;
  const next = ids.slice();
  const [moved] = next.splice(from, 1);
  next.splice(to, 0, moved);
  return next;
}

export function enableReorder(list, onReorder) {
  let dragId = null;
  list.addEventListener("dragstart", (e) => {
    const li = e.target.closest("li[data-id]");
    if (!li) return;
    dragId = li.dataset.id;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", dragId); // Firefox needs some data set
    li.classList.add("dragging");
  });
  list.addEventListener("dragover", (e) => {
    if (dragId === null) return;
    e.preventDefault(); // required to allow drop
    e.dataTransfer.dropEffect = "move";
  });
  list.addEventListener("drop", (e) => {
    e.preventDefault();
    const li = e.target.closest("li[data-id]");
    if (!li || dragId === null) return;
    const ids = [...list.querySelectorAll("li[data-id]")].map((n) => n.dataset.id);
    onReorder(moveItem(ids, dragId, li.dataset.id));
  });
  list.addEventListener("dragend", () => {
    dragId = null;
    list.querySelectorAll(".dragging").forEach((n) => n.classList.remove("dragging"));
  });
}
```

## Test idea
`moveItem(["a","b","c"], "a", "c")` must equal `["b","c","a"]`, and `moveItem(ids, "x", "a")` must return `ids` unchanged. Browser check: drag row 1 onto row 3 and confirm the saved order changes.

## DEMANDS line example
`run: "node -e \"import('./reorder.mjs').then(m=>console.log(m.moveItem(['a','b','c'],'a','c').join('')))\""` => `"bca"`.

## Pitfalls
- Without `preventDefault()` in `dragover`, the drop never fires.
- Touch screens do not fire HTML5 drag events on most mobile browsers; add pointer-event handling if mobile matters.
- Use `closest()` because the target can be a child span inside the `<li>`.
