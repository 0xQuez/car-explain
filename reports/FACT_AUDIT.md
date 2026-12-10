# Fact audit

Checked **580** of 612 graded facts. **23** were technically wrong or attributed to the wrong part, and have been rewritten. Three further corrections were made and then reverted, because they replaced a failure consequence with a normal-operation statement.

| # | Question | Was | Now |
|---|---|---|---|
| 1 | `brake-booster-failure` | The pedal alone cannot produce enough force to stop a car quickly, so most cars use a brake booster [1]. | The pedal alone requires excessive force to stop a car quickly, so most cars use a brake booster. |
| 2 | `brake-booster-function` | The pedal alone cannot produce enough force to stop a car quickly, so most cars use a brake booster [1]. | The pedal alone requires excessive force to stop a car quickly, so most cars use a brake booster. |
| 3 | `brake-pad-role` | Brake pads press against the brake disc or drum to create friction. | Brake pads press against the brake disc; brake shoes press against the drum. |
| 4 | `connecting-rod-function` | It converts reciprocating piston motion into rotating crankshaft motion. | The connecting rod connects the piston to the crankshaft and transmits force; the crankshaft converts reciprocating piston motion into rotation. |
| 5 | `connecting-rod-role` | It converts the piston's reciprocating motion into crankshaft rotation. | It transmits the piston's reciprocating motion to the crankshaft, which converts it into rotation. |
| 6 | `crankshaft-role` | It coordinates the firing order of the cylinders. | The camshaft and ignition/injection timing coordinate the firing order; the crankshaft converts reciprocating piston motion into rotation. |
| 7 | `cylinder-head-function` | It controls intake and exhaust gas flow through the valves. | The valves, actuated by the valvetrain, control intake and exhaust gas flow; the cylinder head houses the valves and ports. |
| 8 | `ecu-failure` | The check engine light typically illuminates when the ECU fails. | The check engine light is typically turned on by the ECU when it detects an engine or emissions fault, not when the ECU itself fails. |
| 9 | `electrical-overview` | Turning the key closes a circuit to a starter motor, which cranks the engine at several hundred amps. | Turning the key energizes the starter solenoid/relay, which closes the high-current circuit to the starter motor; the starter motor then cranks the engine, drawing several hundred amps. |
| 10 | `engine-overview` | That push turns a crankshaft, and the crankshaft turns the gearbox, the driveshafts and finally the wheels. | That push turns a crankshaft; the crankshaft drives the gearbox, which turns the driveshafts and finally the wheels. |
| 11 | `exhaust-overview` | A catalytic converter then changes the harmful parts: it turns hydrocarbons, carbon monoxide and unburnt fuel into water and carbon dioxide, and it reduces nitrogen oxides [1]. | A catalytic converter oxidizes carbon monoxide to carbon dioxide and unburnt hydrocarbons to water and carbon dioxide, and reduces nitrogen oxides to nitrogen and oxygen. |
| 12 | `fuel-system-overview` | Fuel is sprayed in by injectors, one per cylinder, timed to the moment the intake valve opens. | Fuel is sprayed by injectors, typically one per cylinder, with injection timing depending on the system and not necessarily at intake valve opening. |
| 13 | `fuel-tank-role` | It supplies fuel to the fuel pump and injectors. | The fuel tank stores fuel and supplies it to the fuel pump, which delivers it to the injectors. |
| 14 | `fuse-box-failure` | A fuse can fail by blowing from a short circuit or overload, by a loose connection causing intermittent contact, or by being replaced with the wrong rating [1][2][5]. | A fuse can fail by blowing from a short circuit or overload. A loose fuse-holder connection can cause intermittent contact or overheating, and fitting a fuse with the wrong rating can leave the circuit unprotected or cause nuisance blowing. |
| 15 | `ignition-overview` | The coil is an electromagnetic device that converts low-tension current from the battery to high-tension current [1]. | The coil is an electromagnetic device that converts the battery's low voltage into the high voltage needed for the spark plugs. |
| 16 | `lsd-failure` | Traction is reduced because torque is not transferred to the wheel with grip. | In an open or failed limited-slip differential, traction can be reduced because torque is not transferred to the wheel with grip. |
| 17 | `lsd-role` | An open differential sends torque to the wheel with less resistance, unlike a limited-slip unit. | A limited-slip differential transfers torque toward the wheel with more traction when one wheel slips, while an open differential applies approximately equal torque to both driven wheels. |
| 18 | `master-cylinder-function` | A piston displaces brake fluid from the reservoir into the brake lines. | A piston pressurizes brake fluid in the master cylinder and forces it into the brake lines. |
| 19 | `muffler-role` | It routes exhaust gases away from the vehicle. | The exhaust system/tailpipe routes exhaust gases away from the vehicle; the muffler reduces exhaust noise. |
| 20 | `oil-filter-failure` | External leakage or bypass can cause oil pressure loss and severe engine damage. | External leakage can cause oil pressure loss and severe engine damage, but a filter bypass valve opens to maintain oil flow when the filter is clogged. |
| 21 | `piston-function` | The connecting rod converts piston linear motion into crankshaft rotation. | The connecting rod transmits force between the piston and crankshaft; the crankshaft converts piston linear motion into rotation. |
| 22 | `transmission-overview` | The transmission is the group of parts between the engine and the wheels that carries power to the road. | The drivetrain is the group of parts between the engine and the wheels that carries power to the road. |
| 23 | `turbo-failure` | Debris from a broken compressor or turbine wheel can damage the engine. | Debris from a broken compressor wheel can damage the engine; debris from a broken turbine wheel can damage the exhaust system. |

## Left as-is, but loose

True but weakly written. Not corrected, because a rewrite would move the graded target rather than fix an error.

| Part | Fact | Why it is loose |
|---|---|---|
| air-filter | The air filter supports proper engine operation. | Too broad; it does not specify how the air filter supports operation. |
| anti-roll-bar | The car's cornering balance shifts, typically increasing understeer or oversteer depending on the axle affected. | True but too loose; it does not specify which axle causes which balance change. |
| camshaft | Affected cylinders lose compression and the engine misfires or stalls. | Does not specify the camshaft fault or that compression loss is conditional. |
| camshaft | The camshaft rotates at half the speed of the crankshaft. | Omits the four-stroke qualifier; not true for all engines with camshafts. |
| damper | Excessive body pitch and roll occur during braking, acceleration, and cornering. | Does not mention dampers; excessive pitch and roll is a general symptom and too loose as a damper-specific fact. |
| driveshaft | Vehicle may coast or stall when the driveshaft fails under load. | Too loose: a broken shaft causes loss of drive/coast; a seized shaft can stall. 'May coast or stall' does not specify failure mode. |
| hvac | A fan blows air over it, and the warmed air enters the cabin. | The pronoun 'it' has no clear antecedent. |
| starter | Repair usually means replacing the starter or its worn parts. | Too broad; 'worn parts' is unspecified. |
| starter | The starter can fail in a few ways. | Too broad; it does not specify the failure modes. |
| starter | Only then does the motor spin. | The referent of 'then' is missing, so the sequence is not gradeable as written. |
| transmission-overview | In an automatic car a torque converter does that job with fluid, and a set of planetary gears chooses ratios without interrupting power. | The phrase 'that job' has no clear antecedent. |
| unibody | The structure can fail in a few ways. | Too general; it does not specify the failure modes. |
| unibody | A driver would notice poor alignment, uneven tire wear, or a car that does not track straight. | True symptoms but too general; does not specify they indicate unibody or structural damage. |
| wheel-rim | A driver would notice a hard ride, damaged sidewalls, or a tyre that loses pressure or comes off the wheel. | It lists symptoms without stating the rim-width condition that causes them. |
