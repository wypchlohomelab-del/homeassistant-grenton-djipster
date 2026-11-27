# Values from GATE Modbus and other buses: how they become visible in HA

Status: the rules for user features in grammar mode. Not implemented yet. User features in HA are
tracked as smarthome #51, and Modbus/GATE objects as #50.

## The rule

The integration does **not** map GATE Modbus objects (types 200/201) or other bus objects
directly. A Modbus register can only be tested against the real device behind the GATE, and a
write to a ventilation unit or a heat pump during development is not a test anyone wants. The
installation instead publishes these values as **user features on a CLU**, and HA reads user
features.

```
Modbus device ─ GATE Modbus object ─(Grenton script)─> user feature on the CLU ─> HA entity
                                    <─(Grenton script)─ write script on the CLU <─ HA (set value)
```

Grenton owns the bus: polling, scaling, validation and what a write means. HA sees only named
values. That has three effects:

- The same names can exist on a test CLU with no GATE. A script there sets them to test values,
  and HA is tested end to end.
- When a value later comes from another source (another GATE, a native integration, a different
  device), HA doesn't change.
- The integration stays generic. It knows user features and the naming grammar, not registers.

## Naming (from the installation's grammar)

A feature is exposed when its name matches one of the grammar's `feature_patterns` and its last
word is one of the grammar's `values`. The value word decides the HA entity (domain, device
class, label). Feature names containing a `credential_words` entry are never exposed.

Examples, in the style of the invented grammar in `tests/fixtures/naming_example.yaml`, with
`Temperature`, `Mode` and `Power` as value words:

| Feature | HA |
|---|---|
| `House_Ventilation_Supply_Temperature` | sensor, temperature, on device "Ventilation" |
| `House_Ventilation_Exhaust_Temperature` | sensor, temperature, same device |
| `House_Ventilation_Mode` | select (writable, see below), same device |
| `Ground_Kitchen_Light_Island_Power` | sensor, power, on the device of the object `Ground_Kitchen_Light_Island` |

**Devices.** A feature joins the device of an exposed object when the feature name, without its
value word, is that object's name (the last example). Otherwise its device is named after the
first word of the `thing` part, in the same floor and room. All `House_Ventilation_…` features
form one device, "Ventilation", with one entity per value. That is the wrapper the installation
builds: it decides what belongs together by naming it.

## Reading

Grenton keeps each feature current. Bind the source object's OnValueChange to a script that writes
the feature (`setVar`, or the feature setter). The integration subscribes to the features over the
CLU's push, as it does for object values. There is no polling and no periodic refresh in HA.

## Writing

A feature is writable only when its value word's role in the grammar is a writable domain
(`number`, `select`, `switch`) and the grammar names a write script for it. The integration then
calls that script with the new value. It never writes the feature itself. The script validates,
writes the register and updates the feature, and HA shows the value once the feature reports
back.

Grammar keys (proposed):

```yaml
values:
  Mode:     {domain: select, label: Mode, options: [Off, Low, High], write: true}
  Setpoint: {domain: number, label: Setpoint, min: 10, max: 30, step: 0.5, write: true}
write_script: '{feature}_Set'     # House_Ventilation_Mode -> House_Ventilation_Mode_Set(value)
```

`write_script` belongs to the grammar because the word is in the installation's language. A
writable value whose script doesn't exist on the CLU is shown read-only and reported by the name
check.

## What the installation provides

1. On the CLU (or a GATE the integration connects to), one user feature per value, named by the
   grammar.
2. A script per source object that keeps the feature current.
3. For writable values, a write script named by `write_script`.
4. On the test CLU, the same features and write scripts, fed by a test script instead of the
   bus.

Alarm zones (Satel GATE) can use the same route when the alarm can't be tested in the dev
environment. Otherwise their read-only state is a candidate for direct mapping.
