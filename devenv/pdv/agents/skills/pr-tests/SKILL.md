---
name: pr-tests
description: Run a Penpot pull request's user-level test suite in the developer's own browser with browse, against a workspace that pdv runs. Covers opening the workspace's Penpot, logging in through a hand-off, drawing and editing shapes on the canvas, checking the result with screenshots, and reporting each case as passed or failed. Use it when asked to test a pull request, an issue's fix or a feature by using Penpot as a person would.
---

# Testing a pull request in the browser

You drive the developer's Chrome through browse's tools (`navigate`,
`snapshot`, `click`, `fill`, `drag`, `screenshot`, `handoff`, `tabs`).
Each workspace has a Chrome window of its own, opened and paired by
`pdv browser`; browse's tools reach only that window.

## Before the first case

- The workspace runs the pull request's branch, and its frontend and
  backend are ready: `pdv svc status`. `pdv svc ensure frontend backend`
  starts what is missing.
- The address is the workspace's public one, on the host:
  `$PENPOT_PUBLIC_URI` inside the container, the `penpot` line of
  `pdv ws status` on the host. `https://localhost:3449` inside the
  container is not it: the browser runs on the host.
- browse's `status` tool says whether a browser is connected. When none
  is, stop and ask the developer to run `pdv browser` for the workspace;
  do not install or pair anything yourself.

## Running the cases

- Open one tab group per suite: `navigate` with `group` set to the pull
  request's number or branch. Keep every tab of the suite in it.
- When a page asks for a login, a password or a certificate warning,
  call `handoff` with one sentence of what to do ("Log in to Penpot,
  then click Continue"), then read the page again. Never type a password
  you were not given.
- Read the page with `snapshot` and act on its refs; take a
  `screenshot` to check what the canvas shows, since shapes are drawn on
  a canvas that `snapshot` cannot read.
- To draw a shape, select its tool (a click, or its key: `r` for a
  rectangle, `e` for an ellipse, `b` for a board), then `drag` with
  `steps` of 40 or more. With fewer steps Penpot takes the drag as a
  click and makes a default 100 × 100 shape.
- Coordinates are the tab's: read the viewport's position from the
  page before dragging, and keep shapes inside it.
- Make your own drafts for tests that edit files; do not change files
  the developer did not name.

## Reporting

One line per case: its name, passed or failed, and for a failure what
was expected, what happened and a screenshot's path. Leave a failed
case's tab open and say its id, so the developer can look at it.
Close the group's other tabs at the end (`tabs` with `action: close`
and the group).
