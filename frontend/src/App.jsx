import { useState } from 'react'
import NotebookList from './components/NotebookList.jsx'
import NotebookView from './components/NotebookView.jsx'
import Settings from './components/Settings.jsx'

/*
  Three screens, so a single piece of state still beats pulling in a router.
  view is either { name: 'home' }, { name: 'notebook', id } or { name: 'settings' }.
*/
export default function App() {
  const [view, setView] = useState({ name: 'home' })

  if (view.name === 'notebook') {
    return (
      <NotebookView
        id={view.id}
        onBack={() => setView({ name: 'home' })}
        onSettings={() => setView({ name: 'settings' })}
      />
    )
  }
  if (view.name === 'settings') {
    return <Settings onBack={() => setView({ name: 'home' })} />
  }
  return (
    <NotebookList
      onOpen={(id) => setView({ name: 'notebook', id })}
      onSettings={() => setView({ name: 'settings' })}
    />
  )
}
