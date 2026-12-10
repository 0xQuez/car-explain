# Live RAG evaluation

Endpoint: `POST /api/ask` · 2026-12-03T02:29:22 · 204 questions

## Headline

| Measure | Value | What it means |
|---|---|---|
| Retrieval hit@6 | 100.0% | a passage tagged for the expected part came back |
| Retrieval hit@1 | 98.5% | that passage was ranked first |
| Citation coverage | 99.3% | answer sentences that carry a citation |
| Citation support | 88.3% | sentences whose cited passage contains their key terms |
| Correctness (1-5) | 4.33 | judged against the gold reference |
| Key point coverage | 84% | share of gold key points stated in the answer |
| Pass rate (4-5) | 75.0% | answers a reviewer would accept |

## Is the answer written or pasted?

Longest run of consecutive words shared between an answer and the passage it cites. A pasted answer scores high; a written one scores low.

| Measure | Value |
|---|---|
| Mean longest run | 8.9 words |
| Worst case | 21 words |
| Answers with an 8-word or longer copied run | 67.6% |

## By question type

| Type | n | hit@6 | score | coverage | pass |
|---|---|---|---|---|---|
| system | 12 | 100.0% | 3.75 | 69% | 50.0% |
| component | 192 | 100.0% | 4.37 | 85% | 76.6% |

## Fitted vs held-out

The panels were written with a checklist drawn from the dev split. These 20 questions never touched that checklist, so their score is the honest generalisation figure.

| Split | n | score | pass | coverage |
|---|---|---|---|---|
| dev (used for checklists) | 184 | 4.39 | 78% | 85% |
| held-out | 20 | 3.80 | 50% | 75% |

## By gold confidence

| Gold source | n | score | coverage | pass |
|---|---|---|---|---|
| authored | 45 | 3.87 | 72% | 53.3% |
| verified | 135 | 4.53 | 90% | 83.7% |
| partial | 18 | 4.11 | 78% | 66.7% |
| provisional | 6 | 4.00 | 67% | 66.7% |

## By question template

| Template | n | score | pass |
|---|---|---|---|
| overview | 12 | 3.75 | 50.0% |
| function | 64 | 4.73 | 90.6% |
| role | 64 | 4.47 | 85.9% |
| failure | 64 | 3.91 | 53.1% |

## By system

| System | n | score | pass |
|---|---|---|---|
| wheels-tires | 10 | 3.80 | 40.0% |
| drivetrain | 13 | 4.00 | 61.5% |
| brakes | 16 | 4.06 | 62.5% |
| electrical | 16 | 4.06 | 68.8% |
| ignition | 13 | 4.15 | 76.9% |
| transmission | 16 | 4.31 | 68.8% |
| suspension | 19 | 4.37 | 73.7% |
| cooling | 16 | 4.50 | 87.5% |
| exhaust | 16 | 4.50 | 81.2% |
| fuel-system | 25 | 4.52 | 80.0% |
| body-safety | 16 | 4.56 | 87.5% |
| engine | 28 | 4.57 | 85.7% |

## Refusals

5 of 204 answers (2%) say the library does not cover the question. Those are honest, and each one names a hole.

| Question | Missing |
|---|---|
| What happens when a fuel tank fails? | fuel-tank |
| What happens when a throttle body fails? | throttle-body |
| How does the spark plug work? | spark-plug |
| What happens when a distributor fails? | distributor |
| What job does the brake disc do in a car? | brake-disc |

## Worst 20

### lsd-failure — What happens when a limited-slip differential fails? (score 2, coverage 0.0)

> A limited-slip differential normally allows wheels to turn at different speeds while capping how large that difference can be [3][4]. It does this by generating internal resistance against speed differences between the output shafts [5]. When the clutch packs wear out or overheat, this limiting effect weakens [3]. Contaminated or leaking fluid can also lead to failure [3]. In a viscous LSD, the si

judge: Mentions failure causes and vague drive loss, but misses open-diff behavior and noises.

### can-bus-failure — What happens when a can bus fails? (score 2, coverage 0.0)

> CAN bus failures can come from open or shorted wiring, interference, or an internal fault in any attached module [1]. A driver would notice warning lights as a result [1]. The bus itself is the wiring backbone of the car's electrical system, carrying messages between computers [1]. When two nodes transmit at once, the one with the higher priority wins and the other waits, so messages do not collid

judge: Correct CAN facts but misses all three key points; no diagnosis/two-wire/copper details.

### anti-roll-bar-failure — What happens when an anti-roll bar fails? (score 2, coverage 0.33)

> An anti-roll bar links the left and right sides of one axle through a torsion spring [1]. It resists body roll in corners by adding roll stiffness [1]. The rubber mounting bushes carry heavy loads and wear out gradually over the years [1]. As they age, the rubber hardens and cracks, and oil contamination can soften or destroy them [1]. Worn bushes let the bar move, which you can check by pushing a

judge: Focuses on worn bushes, not bar failure; only notes increased body roll.

### distributor-failure — What happens when a distributor fails? (score 2, coverage 0.33)

> A distributor sits atop the engine and is driven by the camshaft or oil pump shaft [1]. It sends high-voltage current from the ignition coil to each spark plug in the firing order [1]. It can fail in three main ways, including oil leaks and wear in older units [1]. A missing layer of dielectric grease under a GM HEI or Ford TFI module can cause that module to fail soon [2]. Without the grease, the

judge: Describes function and failure modes but omits spark loss and symptoms; only notes camshaft/oil-pump drive.

### ecu-failure — What happens when an engine control unit fails? (score 2, coverage 0.0)

> The engine control unit functions as the computer operating the engine, overseeing ignition and fuel injection [1]. It relies on sensor readings to determine spark plug firing timing and fuel quantity [1]. It receives inputs including airflow, throttle position, oxygen, and crankshaft position [1]. Failure sources include faulty sensors supplying incorrect data, compromised wiring, or damage from 

judge: Vague; omits no-start/stall, check-engine-light nuance, and diagnostic circuit checks.

### half-shaft-failure — What happens when a half shaft fails? (score 3, coverage 0.67)

> A half shaft, also called a drive axle or CV axle, carries engine torque from the transaxle to the front wheel hub while steering and suspension move [1]. Its wheel-end ball joint allows a wide bend angle, and its gearbox-end tripod joint allows the shaft's length to change with suspension travel [1]. Failure usually starts when a rubber boot splits, letting grease out and grit in, so the joint so

judge: Covers key points 1 and 3, but omits repair/replacement and adds incorrect rear-wheel claim.

### transmission-overview — What does the transmission and clutch do? (score 3, coverage 0.0)

> The transmission delivers the engine's power to the road and aligns engine speed with road speed, keeping the engine within its useful range [1]. In a manual vehicle, the clutch engages and disengages the engine [1]. A driven plate featuring friction linings on both sides is pressed against the flywheel by a diaphragm spring, allowing drive to be taken up smoothly [1]. Depressing the pedal forces 

judge: Correct manual clutch and transmission basics, but omits automatic, drivetrain, and final drive key points.

### valves-failure — What happens when a valves and valvetrain fails? (score 3, coverage 0.67)

> The valvetrain controls the intake and exhaust valves, with the intake letting in air and fuel and the exhaust releasing burnt gas [1]. Camshaft lobes open the valves while valve springs close them [1]. A slipped timing belt or chain can let a piston hit a valve, and at high speed a spring that cannot control the valvetrain causes valve float [1]. The driver may notice rough running or a loss of p

judge: Covers slip and valve float, but omits repair and engine destruction.

### tire-failure — What happens when a tire fails? (score 3, coverage 0.67)

> A tire failure means losing inflation pressure or structural integrity [1]. Typical modes include belt separation, cracking, bulges and blowouts [1], and manufacturing defects are sometimes the cause [1]. A blowout can make you lose control and pull toward the failed tire [1]. Belt separation can be belt-to-belt, tread and belt, or belt edge separation [2], and belt-to-belt separation may come fro

judge: Covers failure definition and blowout effects, but omits driver response actions.

### clutch-role — What job does the clutch do in a car? (score 3, coverage 0.67)

> The clutch is positioned between the engine and gearbox, linking and unlinking engine power to the transmission [1]. It functions as a friction coupling: a driven plate featuring friction linings on both sides is squeezed between the flywheel and a pressure plate [1]. A diaphragm spring within the pressure plate forces the plate against the flywheel, allowing torque to be transmitted via friction 

judge: Covers connection/disconnection and gear changes/start, but omits engine idling while stationary.

### abs-failure — What happens when an anti-lock braking system fails? (score 3, coverage 0.33)

> Typical ABS problems involve a wheel speed sensor that has failed, wiring that is damaged, or a hydraulic unit that is faulty [1]. Such issues generally illuminate the ABS warning light and cause the system to be disabled [1]. What the driver observes is the ABS warning light remaining on [1]. Under normal operation, ABS stops wheel lockup during hard braking and allows the driver to steer while b

judge: States ABS light and disablement, but omits base braking and lockup consequence.

### wheels-tires-overview — What do the wheels and tires do? (score 3, coverage 0.33)

> The wheels and tires are positioned at every corner of the car, fastened to the hub and attached to the suspension, allowing them to travel up and down on springs and dampers [1]. The tire is a rubber ring that encircles the wheel rim, shielding it and serving as a pliable cushion that soaks up shock [1]. It maintains the wheel in near-constant contact with the ground, and its tread supplies grip 

judge: Covers rim protection, cushioning, and road contact; omits tire pressure and failure modes.

### maf-sensor-failure — What happens when a mass airflow sensor fails? (score 3, coverage 0.33)

> When a mass airflow sensor fails, the ECU loses its intake air mass measurement and substitutes a default or calculated airflow value [1]. These sensors often develop intermittent problems from internal electrical failures, and frequency distortion is common as they begin to fail [2]. A tap test can give conclusive results when checking a failing sensor [2]. A dirty MAF sensor can cause drivabilit

judge: Covers loss of MAF and default substitution, but omits throttle/engine-speed basis and key symptoms.

### can-bus-function — How does the can bus work? (score 3, coverage 0.67)

> The CAN bus serves as the wiring backbone of a car's electrical system, consisting of a twisted pair of wires that connects electronic control units [1]. All computers connect to the same two-wire pair, and signals are broadcast so any node on the network can receive the messages [1]. Every message includes an identifier indicating its content, and each computer independently determines whether to

judge: Covers identifier/listening and two-wire bus, but omits dozens of computers/copper rationale.

### fuse-box-failure — What happens when a fuse box fails? (score 3, coverage 0.67)

> A fuse box is a holder that keeps fuses together, usually with relays beside them, and connects the battery supply to the circuits it protects [1]. A fuse is a deliberate weak point that stops a wire from overheating and starting a fire when too much current flows [1]. Current passes through a thin metal strip inside the fuse, and if too much current flows, the strip melts and breaks the circuit [

judge: Covers deliberate weak point and short/overload blowing, but omits wrong-rating and loose-holder details.

### brake-disc-failure — What happens when a brake disc fails? (score 3, coverage 0.33)

> A brake disc is a round metal plate mounted to the wheel hub that rotates with the wheel [1]. The pads clamp the rotating disc, and friction turns kinetic energy into heat that the disc dissipates [1]. A caliper piston may seize, so the pad does not press the disc promptly, causing uneven braking or a skid [1]. A piston that fails to retract, often after long outdoor storage, is another failure ca

judge: Covers replacement for cracks but omits braking loss and vibration/control symptoms.

### driveshaft-failure — What happens when a driveshaft fails? (score 3, coverage 0.33)

> A driveshaft carries torque from the transmission or transfer case to the differential [1]. Universal or CV joints at its ends handle suspension movement and changes in driveline angle [1]. A worn joint can clonk, and rust-coloured dust around a joint means its bearings are breaking up, so the joint or shaft should be replaced immediately [1]. As CV joint workings wear, the joint becomes less stab

judge: Covers breakage and secondary damage, but omits loss of drive and coast/stall.

### body-safety-overview — What does the body, structure and safety do? (score 3, coverage 0.33)

> The body is the shell around the cabin that you sit in, and it connects to the front and rear suspension and the powertrain [1]. The unibody carries all the loads the vehicle experiences [2]. In a crash, the front and rear sections and crumple zones bend and crush to absorb the impact's energy [1][2]. The passenger cell is reinforced to stay open and hold its shape to protect occupants [1][2]. Sea

judge: Covers unibody loads and safety, but omits chassis alternatives, lighter shell, and HVAC.

### o2-sensor-failure — What happens when an oxygen sensor fails? (score 3, coverage 0.67)

> An O2 sensor is located in the exhaust manifold and links to the engine control unit via its wiring [1]. It gauges how much oxygen remains in the exhaust gas following combustion [1]. The term lambda sensor is used because lambda denotes the air–fuel ratio [1]. It indicates whether the engine is running rich or lean, and the ECU relies on this to continuously adjust the fuel mixture [1]. Failure o

judge: Covers loss of O2 feedback and symptoms, but omits open-loop/default fuel control.

### cv-joint-failure — What happens when a constant-velocity joint fails? (score 3, coverage 0.67)

> A cracked or split boot lets contaminants into the joint, which then wears quickly or fails completely [3]. A split boot lets dirt reach the joint, and it fails soon after, usually clicking on turns [6]. The joint can also wear and shudder under acceleration, or clunk when load changes [6]. A driver would notice clicking that gets louder on tighter turns, grease splattered near the wheel, and vibr

judge: Covers clicking and boot contamination/wear, but misses loss of drive or seizure.


## What to author next

Components the corpus cannot explain, worst first:

| Component | Questions refused |
|---|---|
| fuel-tank | 1 |
| throttle-body | 1 |
| spark-plug | 1 |
| distributor | 1 |
| brake-disc | 1 |
