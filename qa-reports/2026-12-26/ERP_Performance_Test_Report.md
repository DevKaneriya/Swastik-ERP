# Performance test report

The 59 project tests completed in 108.02 seconds on this local machine; the final expanded browser test completed in 169.50 seconds including two deliberate 61-second throttle-window waits. These are test-run durations, not production performance benchmarks.

The project's populated-restore test emits query counts for selected report/dashboard requests, but this run did not retain a controlled, repeatable timing baseline. No conclusion about latency, throughput, N+1 issues, memory consumption, large datasets, concurrency capacity or service-level objectives is supported. Load testing and production performance testing were not performed.
