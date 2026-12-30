// The return value is rendered as React text, never as HTML.
export function releaseText(body: string) {
  return body.replace(/\r/g, "")
    .replace(/^#{1,6}[ \t]+/gm, "")
    .replace(/^([-*+]) /gm, "• ")
    .replace(/!?\[([^\]\n]+)\]\([^)\n]*\)/g, "$1")
    .replace(/\*\*([^*\n]+)\*\*/g, "$1")
    .replace(/`([^`\n]+)`/g, "$1");
}
