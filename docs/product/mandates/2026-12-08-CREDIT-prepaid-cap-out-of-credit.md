<!-- Owner mandate CREDIT (prepaid DeepSeek balance as the interim cap; out-of-credit handling; proceed to H1.2 with the AndroidControl toolchain), recorded verbatim from the principal session transcript (received 2026-12-08T14:55:42.771Z). Never edit. -->



<pasted_content id="db3f">
H1.0 accepted, and thanks for the D147 corrections.

Interim spending control until step 3: DeepSeek is prepaid credit. When
the balance hits zero, requests stop until I top up. That is the hard cap
on worker spend. Record it in STATUS_AUDIT/BILLMODES as the current
control (owner-managed prepaid balance). Show the DeepSeek balance in
Connections when convenient (already planned).

Out-of-credit handling (goal; how is your call): when DeepSeek refuses
for insufficient balance, NEXUS must recognise it as "out of credit", not
a generic failure. No retries and no backoff loop (it can never succeed
until I top up). Affected tasks are parked with a clear reason, further
DeepSeek dispatch pauses, and I get a visible owner alert ("DeepSeek
credit exhausted: top up to continue"). After a top-up, I resume with
one action. Test it with a stubbed insufficient-balance response, legit
path included.

Proceed: gate → push → API pause-display fix → H1.2. For H1.2, the Low
qualification includes the AndroidControl toolchain (JDK 17, offline
Gradle with a read-only dependency cache, Android SDK read-only, no adb),
as agreed earlier.
</pasted_content id="db3f">
