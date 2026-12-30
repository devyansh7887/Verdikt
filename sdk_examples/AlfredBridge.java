package local.alfred;

import java.time.Instant;
import java.util.List;
import java.util.function.Supplier;

/** Exercise two pinned policy classes without loading the application or its stores. */
public final class AlfredBridge {
    private static final Instant CLOCK = Instant.parse("2026-04-06T04:30:00Z"); // Monday 10am IST
    private static final long EPOCH = System.currentTimeMillis() * 1_000_000;
    private static final long BASE = System.nanoTime();

    private static <T> T step(String name, String input, Supplier<T> call) {
        long start = System.nanoTime();
        T value = call.get();
        long end = System.nanoTime();
        System.out.println(String.join("\t", name, input, value.toString(),
            Long.toString(EPOCH + (start - BASE)), Long.toString(EPOCH + (end - BASE))));
        return value;
    }

    public static void main(String[] args) {
        // Source calendar persists across both variants. Only the bridge read changes.
        List<Instant> calendar = List.of(CLOCK);
        var profile = new Matching.Profile("Backend", "Noida", false, 2, "Java SQL");
        var proof = new Matching.Proof("https://example.invalid/role", CLOCK, "Requires Java and SQL");
        String role = args[0];
        var tags = step("tags", proof.text(), () -> Matching.tags(proof.text()));
        var vacancy = new Matching.Opportunity(role, "Noida", "1 year", tags, proof,
            null, null, null, 0, null, null);
        boolean eligible = step("match", role, () -> Matching.evaluate(profile, vacancy, CLOCK).eligible());
        String slot = "none";
        if (eligible) {
            List<Instant> busy = step("reservations", calendar.toString(),
                () -> args[1].equals("omit") ? List.<Instant>of() : calendar);
            slot = step("schedule", "requested " + CLOCK + " busy " + busy,
                () -> Pacing.slot(CLOCK, CLOCK, busy, 5)).toString();
        }
        String plan = slot;
        step("finish", plan, () -> plan);
    }
}
