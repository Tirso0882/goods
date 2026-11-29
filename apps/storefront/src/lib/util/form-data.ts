/**
 * A text field of a submitted form. A field the form doesn't have, or a file,
 * reads as "".
 */
export const formText = (formData: FormData, name: string): string => {
  const value = formData.get(name)
  return typeof value === "string" ? value : ""
}
