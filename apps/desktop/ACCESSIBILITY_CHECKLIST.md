# Desktop accessibility acceptance — W053

Source implementation only. Native WebView, keyboard, screen-reader and visual testing remain unverified. Run against a disposable local backend and an offline fixture campaign on supported Windows/Linux builds; record OS, WebView, assistive technology, viewport, commit and observed results.

## Navigation and keyboard
- First Tab reaches a visible Skip to workspace link. Enter focuses the page heading. Subsequent Tab enters workspace controls without traversing every navigation item.
- Navigate each sidebar button with Tab/Shift+Tab and activate with Enter/Space. The selected button reports current page; newly selected page heading receives focus. Initial launch does not steal focus. No custom global keyboard handlers or keyboard traps.
- Tab through native inputs, select menus, checkboxes, buttons, summaries, and queue table scroll regions. Focus is visible on the dark background and in Windows forced-colors mode. Tab away from all scroll regions.
- Confirm repeated queue tables announce their caption and column/row headers. Horizontal scrolling must not hide the entire workspace.
- Verify backup preview checkbox stays compact, label toggles it, busy and error status is announced, and no write operation is exposed.

## Reflow and state
- Test 1280×800, native minimum 800×600, increased system font scaling and browser-only narrow 650/375 CSS viewport (not a supported native window size claim).
- Navigation, toolbar, labels, inputs and long campaign names wrap without whole-page horizontal overflow; tables may scroll within their own regions.
- Verify dashboard loading, offline backend, empty campaigns and loaded records. Page navigation/pagination announcements should be concise.
- Continue separate form-error and asynchronous status review; verify modal/inline confirmation focus restoration and all remaining table header associations.

Record failures individually. Source review is not WCAG conformance or an accessibility certification. Do not mark native checks passed on Python CI evidence.

## Inline confirmation focus (cycle 115)
- Open campaign create/edit/duplicate/resume, media task cancel/retry, discovery job cancellation, local permission/candidate review and simulated account confirmations using keyboard. Focus should move into the named inline region; no modal trap.
- Cancel/Back should restore focus to the initiating control if still enabled, otherwise to the panel heading. Confirm and refresh paths may remove the initiating row; verify the heading fallback. If the user already moved focus elsewhere, verify the update does not steal it.
- Check delayed preview completion, switching pages during a request, and React StrictMode. Folder editor/details/scan and remaining async paths still require separate focus review. No test evidence is implied by this checklist.

## Follow-up focus paths (cycle 126)
- Open folder registration and details by keyboard. Cancel registration/close details should return to the initiating row or panel heading. Editing disabled-folder filters opens a nested region; Back returns to folder details without applying changes.
- Open scan confirmation, cancel and confirm; confirm remains visible and busy during the request, then returns focus to the scan trigger or history heading. Verify no competing mutation controls while confirmation is open. Native enable/disable confirmation remains unchanged.
- Simulate delayed folder history/preview and refresh while pending; stale campaign/page responses must not reopen an old editor. Switch away from Campaigns during a delayed detail request and return; no stale editor should open.
- Open source audit and inspection history, then close; return focus to the initiating row or panel heading. Review actions must be mutually exclusive. Check refresh during delayed candidate/permission previews and focus moved elsewhere.
- Test StrictMode, actual keyboard and WebView behavior on Windows/Linux; all checks remain unexecuted.

## Cost and maintenance panels (cycles 136–137)
- Verify keyboard and screen-reader report form controls, busy/error/partial status announcements, retention cutoff validation and scrolling table captions. Confirm a missing or incompatible DB is visibly distinguished from a passed check. Check switching panels during a delayed read. Verify no preferences or database records change. Native tests unexecuted.
