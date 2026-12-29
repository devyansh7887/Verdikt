"""Export actual SDK spans for a local lookup. No file contents leave the process."""

import os
from pathlib import Path

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import StatusCode


def send() -> str:
    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": "local-lookup", "service.version": "1"}
        )
    )
    provider.add_span_processor(
        SimpleSpanProcessor(
            OTLPSpanExporter(
                endpoint="http://127.0.0.1:8010/v1/traces",
                headers={"Authorization": "Bearer " + os.environ["INGEST_TOKEN"]},
            )
        )
    )
    tracer = provider.get_tracer("verdikt.lookup")
    with tracer.start_as_current_span(
        "lookup",
        attributes={
            "verdikt.task_id": "find-spec",
            "verdikt.dataset_version": "sdk-example",
        },
    ) as root:
        with tracer.start_as_current_span(
            "find", attributes={"gen_ai.tool.name": "exists"}
        ) as leaf:
            found = Path("SPEC.md").is_file()
            leaf.set_status(StatusCode.OK if found else StatusCode.ERROR)
        root.set_attribute("verdikt.outcome", "pass" if found else "fail")
        trace = f"{root.get_span_context().trace_id:032x}"
    provider.shutdown()
    return trace


if __name__ == "__main__":
    print(send())
