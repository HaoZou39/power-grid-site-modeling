/** Generate a write identity on both HTTP intranets and secure origins. */
export function operationId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("");
}
