import { CircleHelp, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'

const preference = 'unleak.guide.dismissed'

export function GettingStarted() {
  const dialog = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(() => {
    try {
      return !localStorage.getItem(preference)
    } catch {
      return true
    }
  })

  useEffect(() => {
    const element = dialog.current!
    if (open) element.showModal()
    return () => element.close()
  }, [open])

  function dismiss() {
    setOpen(false)
    try {
      localStorage.setItem(preference, '1')
    } catch {
      // The guide still works when browser storage is unavailable.
    }
  }

  return (
    <>
      <Button variant="ghost" onClick={() => setOpen(true)} className="px-2">
        <CircleHelp size={17} aria-hidden />Getting started
      </Button>
      <dialog ref={dialog} aria-labelledby="guide-title" onCancel={dismiss}
        className="m-auto max-h-[90dvh] w-[min(30rem,92vw)] rounded-3xl bg-surface p-6 text-ink backdrop:bg-black/60 sm:p-8">
        <div className="flex items-center justify-between gap-2">
          <h2 id="guide-title" className="text-2xl font-bold">Your first inspection</h2>
          <Button variant="ghost" className="size-11 shrink-0 p-0" onClick={dismiss} aria-label="Dismiss guide"><X size={20} /></Button>
        </div>
        <p className="mt-3">Unleak checks prompts for credentials, personal data and prompt injection. Your policies determine the outcome.</p>
        <ol className="my-6 list-decimal space-y-3 pl-5 text-sm">
          <li>Run the demo to see where a request can be blocked.</li>
          <li>In Playground, select PII and press <strong>Inspect prompt</strong>.</li>
          <li>Open Requests to review the findings and matched policies.</li>
        </ol>
        <div className="flex flex-wrap items-center gap-4">
          <Button variant="primary" onClick={dismiss}>Explore the demo</Button>
          <Link className="text-sm font-semibold underline" to="/quickstart" onClick={dismiss}>Connect an app</Link>
        </div>
      </dialog>
    </>
  )
}
