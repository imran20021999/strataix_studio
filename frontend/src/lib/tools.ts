/** Agents store a user's own tool as `custom:<id>`, next to the built-in tool ids. */
export const CUSTOM_TOOL_PREFIX = 'custom:'

export function customToolRef(id: string): string {
  return `${CUSTOM_TOOL_PREFIX}${id}`
}
