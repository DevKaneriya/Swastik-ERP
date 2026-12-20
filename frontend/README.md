# Swastik ERP client

Use the [Windows setup and workflow](../README.md). Run `npm.cmd ci` and
`npm.cmd start` here with Django on 127.0.0.1:8000. The local Angular proxy keeps
cookies same-origin. `npm.cmd test` builds the client and runs the isolated Edge
journey via pytest. Use `npm.cmd run build` for the production bundle alone.

The sign-in and company screen loads the operations workspace on demand. The
typed API client holds access tokens only in memory. Navigation hides unsupported
actions; backend role checks are authoritative. The editor shares one order-line
form between sales and purchasing. Availability and costs come from the server.
