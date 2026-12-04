import { useQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { geocode } from '../api/client'
import { useDebounced } from '../hooks/useDebounced'
import type { Place } from '../types/api'

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  placeholder?: string
}

/** Address search with suggestions (ARIA combobox pattern). */
export default function PlaceInput({ label, value, onChange, placeholder }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const query = useDebounced(text.trim(), 250)

  // Keep the text in step when the place is changed from outside (swap, example trips).
  // Typing also clears the place, but by then the text has moved on, so it is left alone.
  const [prevValue, setPrevValue] = useState(value)
  if (value !== prevValue) {
    setPrevValue(value)
    const changedFromOutside = value ? value.label !== text : text === prevValue?.label
    if (changedFromOutside) setText(value?.label ?? '')
  }

  const suggestions = useQuery({
    queryKey: ['geocode', query.toLowerCase()],
    queryFn: ({ signal }) => geocode(query, signal),
    enabled: open && query.length >= 3 && query !== value?.label,
    staleTime: Infinity,
  })
  const results = suggestions.data?.results ?? []
  const showList = open && query.length >= 3 && query !== value?.label

  function select(place: Place) {
    onChange(place)
    setText(place.label)
    setOpen(false)
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (!showList || results.length === 0) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => (a + 1) % results.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => (a - 1 + results.length) % results.length)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      select(results[active])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-slate-600">
        {label}
      </label>
      <input
        id={id}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={showList && results[active] ? `${id}-opt-${active}` : undefined}
        autoComplete="off"
        className="w-full rounded-full border border-slate-300 px-4 py-2 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
        placeholder={placeholder}
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setActive(0)
          setOpen(true)
          if (value) onChange(null)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul
          id={`${id}-list`}
          role="listbox"
          className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-2xl border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {suggestions.isFetching && results.length === 0 && (
            <li className="px-3 py-2 text-slate-400">Searching…</li>
          )}
          {suggestions.isError && <li className="px-3 py-2 text-red-600">Search unavailable</li>}
          {!suggestions.isFetching && suggestions.isSuccess && results.length === 0 && (
            <li className="px-3 py-2 text-slate-400">No matches</li>
          )}
          {results.map((place, i) => (
            <li
              key={`${place.label}-${i}`}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              className={`cursor-pointer px-3 py-2 ${i === active ? 'bg-blue-50 text-blue-900' : 'text-slate-700'}`}
              // mousedown, not click: fires before the input's blur closes the list
              onMouseDown={(e) => {
                e.preventDefault()
                select(place)
              }}
              onMouseEnter={() => setActive(i)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
