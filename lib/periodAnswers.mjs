/** Serialize server-approved labels into readable patient evidence. */
export function serializePeriodAnswer(form, selections) {
  if (!form?.fields?.length) return null;
  const lines = [];
  for (const field of form.fields) {
    if (field.type === "text") {
      const value = selections[field.id]?.trim().replace(/[\r\n]+/g, " ");
      if (!value) return null;
      lines.push(`${field.label}: ${value}`);
      continue;
    }
    const option = field.options.find(item => item.value === selections[field.id]);
    if (!option) return null;
    lines.push(`${field.label}: ${option.label}`);
  }
  return lines.join("\n");
}
