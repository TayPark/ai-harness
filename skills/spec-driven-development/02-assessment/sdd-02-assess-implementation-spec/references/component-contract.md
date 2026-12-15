# Component inspection

Component structure follows schemas/normalized-requirements.schema.json. Enumerate only identifiable source components. UNSPECIFIED means absent; do not turn absence into non-applicability.

System contract covers data_flow, compatibility, dependency_order, shared_state, concurrency, integration_boundaries, failure_propagation, external_contracts and acceptance_criteria. Build directed producer/consumer edges. Compare types, required fields, error states and versions. Identify cycles, schema conflicts, undeclared mutation and failure propagation. Put missing or conflicting boundaries into integration_gaps with stable G IDs and source evidence or explicit absence. No unspecified dependency may be silently inferred.
