# Compose: form with validation and error text

## When to use
Sign-up, add-record, or settings forms where each field needs an error message under it.

## Files to change
- Add `FormValidationDemo.kt`. Set `package` to your applicationId.
- Show `FormValidationDemo()` from `MainScreen.kt`.

## Code
```kotlin path=FormValidationDemo.kt
package com.example.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

data class FormErrors(val name: String? = null, val email: String? = null, val age: String? = null) {
    val isValid: Boolean get() = name == null && email == null && age == null
}

/** Pure validation: easy to unit test on the JVM. */
fun validateSignup(name: String, email: String, age: String): FormErrors = FormErrors(
    name = if (name.isBlank()) "Name is required" else null,
    email = if (EMAIL_RE.matches(email.trim())) null else "Enter a valid email",
    age = when (val n = age.trim().toIntOrNull()) {
        null -> "Age must be a number"
        in 1..120 -> null
        else -> "Age must be 1-120"
    },
)

private val EMAIL_RE = Regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$")

@Composable
fun FormValidationDemo() {
    var name by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var age by remember { mutableStateOf("") }
    var submitted by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf("") }

    val errors = validateSignup(name, email, age)

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text("Sign up", style = MaterialTheme.typography.headlineSmall)

        OutlinedTextField(
            value = name,
            onValueChange = { name = it },
            label = { Text("Name") },
            singleLine = true,
            isError = submitted && errors.name != null,
            supportingText = { if (submitted) errors.name?.let { Text(it) } },
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = email,
            onValueChange = { email = it },
            label = { Text("Email") },
            singleLine = true,
            isError = submitted && errors.email != null,
            supportingText = { if (submitted) errors.email?.let { Text(it) } },
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = age,
            onValueChange = { age = it },
            label = { Text("Age") },
            singleLine = true,
            isError = submitted && errors.age != null,
            supportingText = { if (submitted) errors.age?.let { Text(it) } },
            modifier = Modifier.fillMaxWidth(),
        )

        Button(onClick = {
            submitted = true
            result = if (errors.isValid) "Saved $name" else "Fix the errors above"
        }) { Text("Submit") }

        if (result.isNotEmpty()) Text(result, style = MaterialTheme.typography.bodyLarge)
    }
}
```

## Test idea
`assertEquals(null, validateSignup("Ana", "ana@x.io", "30").name)` and `assertEquals("Enter a valid email", validateSignup("A","bad","30").email)`.

## DEMANDS line example
`- [ ] Empty name shows an error | flow: tap "Submit"; expect "Name is required"`

## Pitfalls
- Show errors only after the first submit (`submitted`), otherwise the form starts red.
- `supportingText` takes a composable lambda; wrap `Text` in `let` as shown.
- Keep the regex simple; real email checking needs the server.
