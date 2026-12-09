# Form validation with inline messages (no library)

## When to use
A sign-up, add-item or settings form that must show a clear message next to each bad field and block submit until all fields pass.

## Files to change
- `validate.mjs` (new) - pure rules, unit-testable.
- `index.html` - each input gets `<p class="error" id="{name}-error" role="alert"></p>`.
- `app.js` - call `validateForm` on submit and on blur.

## Code
```javascript
// validate.mjs - pure validation rules returning { field: message } for failures.
export const RULES = {
  title: (v) => (v.trim() === "" ? "Title is required." : v.length > 80 ? "Keep the title under 80 characters." : null),
  email: (v) => (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim()) ? null : "Enter an email like name@example.com."),
  qty: (v) => {
    const n = Number(v);
    if (v.trim() === "") return "Quantity is required.";
    if (!Number.isInteger(n) || n < 1) return "Quantity must be a whole number, 1 or more.";
    return null;
  },
};

export function validateForm(values, rules = RULES) {
  const errors = {};
  for (const [field, check] of Object.entries(rules)) {
    const msg = check(String(values[field] ?? ""));
    if (msg) errors[field] = msg;
  }
  return { valid: Object.keys(errors).length === 0, errors };
}

// DOM helper: show or clear messages and mark aria-invalid.
export function showErrors(form, errors) {
  for (const input of form.querySelectorAll("[name]")) {
    const msg = errors[input.name] || "";
    const slot = form.querySelector(`#${input.name}-error`);
    if (slot) slot.textContent = msg;
    input.setAttribute("aria-invalid", msg ? "true" : "false");
  }
}
```

## Test idea
`validateForm({ title: "", email: "x", qty: "0" }).errors` must have all three keys. `validateForm({ title: "a", email: "a@b.co", qty: "2" }).valid === true`.

## DEMANDS line example
`run: "node -e \"import('./validate.mjs').then(m=>console.log(m.validateForm({title:'',email:'',qty:''}).valid))\""` => `"false"`.

## Pitfalls
- Validate on the server too; client checks are for feedback, not security.
- `Number("")` is `0`, so check empty before the numeric test (done above).
- Link each error with `aria-describedby` and use `role="alert"` so screen readers announce it.
