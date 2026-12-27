# Flow diagram

## One customer call

```mermaid
flowchart TD
    start([Start]) --> calling["Calling agent<br/>dial, play the 1/2/3 menu, save every response"]
    calling -->|"no answer or wrong key, tries left"| calling
    calling -->|"1 confirm or 3 reschedule"| detail["Detail agent<br/>ask one question, turn the reply into JSON"]
    calling -->|"2 cancel, no answer, wrong keys,<br/>danger or opt-out"| decision
    detail -->|"something is still missing"| detail
    detail -->|"customer asks a question"| faq["FAQ agent (RAG)<br/>answer from the FAQ and price list,<br/>or say it is not there"]
    faq --> detail
    detail -->|"complete, or cannot continue"| decision["Decision agent<br/>confirm, hold or release the slot, with a reason"]
    decision -->|"unclear, urgent or unanswered question"| human["Human handoff<br/>tell the customer what happens next"]
    decision -->|"clear"| save["Save call<br/>transcript, JSON and decision log"]
    human --> save
    save --> finish([End])
```

## The full day

```mermaid
flowchart LR
    load["Load tomorrow's visits"] --> next["Call next customer<br/>(runs the graph above)"]
    next -->|"more visits"| next
    next -->|"all called"| build["Decision agent<br/>fill free slots from the waiting list,<br/>save the schedule"]
    build --> finish([End])
```

If a call crashes, the day continues: that visit is held and a human is told.
