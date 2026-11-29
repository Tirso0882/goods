import assert from "node:assert/strict"
import { test } from "node:test"

import { formText } from "./form-data.ts"

test("a form's text field reads as its value", () => {
  const formData = new FormData()
  formData.set("email", "shopper@example.com")

  const email = formText(formData, "email")

  assert.equal(email, "shopper@example.com")
})

test("a form's missing field or file reads as empty", () => {
  const formData = new FormData()
  formData.set("upload", new Blob(["x"]), "x.txt")

  const phone = formText(formData, "phone")
  const upload = formText(formData, "upload")

  assert.equal(phone, "")
  assert.equal(upload, "")
})
