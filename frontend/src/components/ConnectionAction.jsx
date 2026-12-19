import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageCircle, UserRoundPlus } from 'lucide-react'
import { connections } from '../api/endpoints'
import { useToast } from './Toast'
import { Button, Field, Modal } from './ui'

export default function ConnectionAction({ studentId, name, status = 'none', connectionId = null, onChange }) {
  const toast = useToast()
  const [state, setState] = useState(status)
  const [id, setId] = useState(connectionId)
  const [note, setNote] = useState('')
  const [modal, setModal] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setState(status)
    setId(connectionId)
  }, [status, connectionId])

  async function act(action, next, success) {
    setBusy(true)
    try {
      const result = await action()
      setState(next)
      if (result?.id) setId(result.id)
      toast.success(success)
      onChange?.(next, result)
      setModal('')
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  function send() {
    return act(() => connections.send({ addressee_id: studentId, message: note.trim() || null }),
      'pending_sent', `Connection request sent to ${name}.`)
  }

  if (state === 'pending_sent') {
    return (
      <div className="flex flex-wrap gap-2 items-center">
        <Button size="sm" variant="secondary" disabled>Request sent</Button>
        <Button size="sm" variant="ghost" loading={busy} onClick={() => act(() => connections.withdraw(id), 'none', 'Request withdrawn.')}>Withdraw</Button>
      </div>
    )
  }
  if (state === 'pending_received') {
    return (
      <div className="flex flex-wrap gap-2">
        <Button size="sm" loading={busy} onClick={() => act(() => connections.respond(id, true), 'connected', `You are now connected with ${name}.`)}>Accept</Button>
        <Button size="sm" variant="secondary" loading={busy} onClick={() => act(() => connections.respond(id, false), 'none', 'Request declined.')}>Decline</Button>
      </div>
    )
  }
  if (state === 'connected') {
    return (
      <>
        <div className="flex flex-wrap gap-2">
          <Link className="btn-primary btn-sm" to="/messages"><MessageCircle size={18} aria-hidden="true" />Message</Link>
          <Button size="sm" variant="secondary" onClick={() => setModal('disconnect')}>Disconnect</Button>
        </div>
        {modal === 'disconnect' && (
          <Modal title={`Disconnect from ${name}?`} onClose={() => setModal('')}
                 footer={<><Button variant="secondary" onClick={() => setModal('')}>Cancel</Button>
                   <Button variant="danger" loading={busy} onClick={() => act(() => connections.disconnect(id), 'none', `Disconnected from ${name}.`)}>Disconnect</Button></>}>
            <p>Your chat will become read-only. You can send a new connection request later.</p>
          </Modal>
        )}
      </>
    )
  }
  return (
    <>
      <Button size="sm" onClick={() => setModal('connect')}><UserRoundPlus size={18} aria-hidden="true" />Connect</Button>
      {modal === 'connect' && (
        <Modal title={`Connect with ${name}`} onClose={() => setModal('')}
               footer={<><Button variant="secondary" onClick={() => setModal('')}>Cancel</Button>
                 <Button loading={busy} disabled={note.length > 300} onClick={send}>Send request</Button></>}>
          <Field label="Note (optional)" hint={`${note.length} of 300 characters`}>
            {(props) => <textarea {...props} className="input" rows={3} maxLength={300} value={note} onChange={(event) => setNote(event.target.value)} />}
          </Field>
        </Modal>
      )}
    </>
  )
}
