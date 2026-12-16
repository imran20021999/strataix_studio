/** Shown on editors when the signed-in role cannot change anything. */
export function ReadOnlyNotice() {
  return (
    <p className="studio__readonly" role="status">
      You have read-only access. Ask a workspace owner for the member role to edit.
    </p>
  )
}
