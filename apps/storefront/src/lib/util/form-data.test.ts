import assert from "node:assert/strict"
import { test } from "node:test"

import { formText } from "./form-data.ts"

test("a form's text field reads as its value, a missing field or a file as empty", () => {
  const formData = new FormData()
  formData.set("email", "shopper@example.com")
  formData.set("upload", new Blob(["x"]), "x.txt")

  assert.equal(formText(formData, "email"), "shopper@example.com")
  assert.equal(formText(formData, "phone"), "")
  assert.equal(formText(formData, "upload"), "")
})
