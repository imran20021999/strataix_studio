import { useCallback, useEffect, useState } from 'react'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Invite, InviteList, Member, MemberList, Role } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { InviteForm } from '../../components/members/InviteForm'
import { ConfirmDialog } from '../../components/ui/Modal'
import { PageHeader } from '../../components/ui/PageHeader'

const ROLES: Role[] = ['owner', 'member', 'viewer']

export default function MembersPage() {
  const { user } = useAuth()
  const [members, setMembers] = useState<Member[]>([])
  const [invites, setInvites] = useState<Invite[]>([])
  const [error, setError] = useState<string | null>(null)
  const [removing, setRemoving] = useState<Member | null>(null)

  const load = useCallback(async () => {
    try {
      const [people, pending] = await Promise.all([
        api.get<MemberList>(endpoints.members.list),
        api.get<InviteList>(endpoints.invites.list),
      ])
      setMembers(people.members)
      setInvites(pending.invites)
    } catch (failure) {
      setError(apiErrorMessage(failure))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  async function attempt(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      await load()
    } catch (failure) {
      setError(apiErrorMessage(failure))
    }
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Members"
        title="Members"
        subtitle="Owners manage people and connections. Members build and run. Viewers read and run."
      />
      {error && (
        <div className="inline-error" role="alert">
          <p>{error}</p>
        </div>
      )}

      <section className="tools-section" aria-labelledby="people-title">
        <h2 className="tools-section__title" id="people-title">
          People
        </h2>
        <ul className="member-list">
          {members.map((member) => (
            <li className="member-row" key={member.id}>
              <span className="member-row__email">
                {member.email}
                {member.id === user?.id && <span className="badge"> You</span>}
              </span>
              <select
                className="field__input member-row__role"
                aria-label={`Role for ${member.email}`}
                value={member.role}
                onChange={(event) =>
                  attempt(() =>
                    api.patch(endpoints.members.detail(member.id), { role: event.target.value }),
                  )
                }
              >
                {ROLES.map((role) => (
                  <option key={role} value={role}>
                    {role}
                  </option>
                ))}
              </select>
              {member.id !== user?.id && (
                <button
                  type="button"
                  className="btn-ghost btn--inline btn--danger-text"
                  onClick={() => setRemoving(member)}
                >
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>

      <InviteForm onCreated={() => void load()} />

      <section className="tools-section" aria-labelledby="pending-title">
        <h2 className="tools-section__title" id="pending-title">
          Pending invites
        </h2>
        {invites.length === 0 && <p className="tools-section__note">No pending invites.</p>}
        <ul className="member-list">
          {invites.map((invite) => (
            <li className="member-row" key={invite.id}>
              <span className="member-row__email">{invite.email}</span>
              <span className="badge">{invite.role}</span>
              <span className="tools-section__note">
                expires {new Date(invite.expiresAt).toLocaleDateString()}
              </span>
              <button
                type="button"
                className="btn-ghost btn--inline btn--danger-text"
                onClick={() => attempt(() => api.delete(endpoints.invites.detail(invite.id)))}
              >
                Revoke
              </button>
            </li>
          ))}
        </ul>
      </section>

      {removing && (
        <ConfirmDialog
          title={`Remove ${removing.email}?`}
          message="They are signed out and lose access. What they created stays in the workspace."
          confirmLabel="Remove member"
          onCancel={() => setRemoving(null)}
          onConfirm={() => {
            const member = removing
            setRemoving(null)
            return attempt(() => api.delete(endpoints.members.detail(member.id)))
          }}
        />
      )}
    </div>
  )
}
