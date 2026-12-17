# Overview

An Observing System Simulation Experiment (OSSE) tests the value of an
observing system before it exists, or before its data are available. A
model run serves as the truth (the *nature run*). Synthetic observations
are sampled from it and assimilated into a separate model, and the
analysis is compared with the truth.

OSSELab builds the synthetic observing network. You describe platforms,
such as moorings, Argo floats, gliders, ships, drifters, radiosondes or
platforms of your own, over a time window and a region. OSSELab works out
where and when each one observes, and what it measures. DART's
`perfect_model_obs` then gives every observation a value from the nature
run.

## The workflow

```text
 describe            generate               get values                 look
 ────────            ────────               ──────────                 ────
 Python or YAML  →   Network.generate()  →  run_osse()               →  osselab.viz
 platforms,          one row per            one obs_seq per window,     maps, sections,
 window, region      observation            via dartobsgen and          animations
                                            perfect_model_obs
```

1. **Describe** the network in Python ({doc}`concepts`, {doc}`platforms`)
   or in a YAML file ({doc}`yaml`).
2. **Generate** the observation table: times, positions, vertical
   coordinates, DART obs types and errors. Save it
   ({doc}`running`), or write it as one `obs_seq` template.
3. **Get values.** {func}`~osselab.run_osse` hands the network to
   dartobsgen. dartobsgen splits it into assimilation windows and runs
   `perfect_model_obs` on each window against the nature run
   ({doc}`dart`).
4. **Look** at the network before you spend computer time on it
   ({doc}`visualization`).

## How it fits with DART's Python tools

| Package | Role here |
|---|---|
| [pyDARTdiags](https://github.com/NCAR/pyDARTdiags) | Reads and writes `obs_seq` files. OSSELab's observation table uses its column names. |
| dartobsgen | Assimilation windows, model states, and running `perfect_model_obs`. An OSSELab network is a dartobsgen `NetworkProvider`. |
| DART | `perfect_model_obs` computes the values; the obs types are DART's. |

OSSELab needs only numpy, pandas, PyYAML and pyDARTdiags to build, save and
plot networks. dartobsgen is needed only to run them
({doc}`../installation`).

## What OSSELab does not do

- It does not compute observation values. `perfect_model_obs` does.
- It does not add observation noise. `perfect_model_obs` draws noise from
  each observation's error variance, and keeps the noise-free value as the
  `truth` copy.
- Platform motion is kinematic: drift is a random process, not the nature
  run's currents.
- With MOM6 model output, every observation in a window takes the model
  state's time (see {doc}`concepts`). OSSELab reports the shift, but it
  does not interpolate in time.
