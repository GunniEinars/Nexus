/** Two-letter avatar initials from a display name: first letters of the first two words that start with a letter
 *  or digit; punctuation such as "(" never becomes an initial. */
export function projectInitials(name: string): string {
  const words = name.split(/[\s\-_/]+/).map((w) => w.replace(/^[^\p{L}\p{N}]+/u, "")).filter(Boolean);
  return words.slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "·";
}
