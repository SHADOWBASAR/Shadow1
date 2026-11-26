;; =============================================================================
;; Project SHADOW: PUMA Symbolic Move Rules in MeTTa (Hyperon Format)
;; Focus: Move 2024 Linearity, Ability Invariance & Multi-LLM Context Hygiene
;; =============================================================================

;; -----------------------------------------------------------------------------
;; 1. Ability System & Types
;; -----------------------------------------------------------------------------
(: Ability Type)
(: copy Ability)
(: drop Ability)
(: store Ability)
(: key Ability)

(: Struct Type)
(: HotPotato Type)
(: OwnedObject Type)
(: SharedObject Type)

;; -----------------------------------------------------------------------------
;; 2. Hot-Potato Linearity Rules
;; A Hot-Potato is a struct that has neither `drop` nor `store`.
;; It MUST be consumed by an unpack / destruction function in the SAME PTB.
;; -----------------------------------------------------------------------------
(= (is-hot-potato $struct)
   (and (not (has-ability $struct drop))
        (not (has-ability $struct store))))

(= (validate-hot-potato-consumption $struct $producer-cmd $consumer-cmd $ptb-scope)
   (if (is-hot-potato $struct)
       (if (and (same-ptb $producer-cmd $consumer-cmd $ptb-scope)
                (consumes-hot-potato $consumer-cmd $struct))
           (Verdict VALID "Hot potato consumed within atomic PTB scope")
           (Verdict VIOLATION "Hot potato dropped or leaked across PTB boundary"))
       (Verdict VALID "Not a hot potato")))

;; -----------------------------------------------------------------------------
;; 3. Key / Store Ability Invariance & Capability / Shared-Object Safety
;; An object with `key` but NOT `store` cannot be transferred via `public_transfer`.
;; A Capability requires `key` and MUST NOT have `copy` or `drop`.
;; A SharedObject requires `key`.
;; -----------------------------------------------------------------------------
(= (can-public-transfer $struct)
   (and (has-ability $struct key)
        (has-ability $struct store)))

(= (validate-transfer-safety $struct $transfer-method)
   (if (== $transfer-method public-transfer)
       (if (can-public-transfer $struct)
           (Verdict VALID "Struct has store ability; public transfer permitted")
           (Verdict VIOLATION "Public transfer attempted on struct lacking store ability"))
       (Verdict VALID "Restricted or module-internal transfer")))

(= (is-capability-safe $struct)
   (and (has-ability $struct key)
        (and (not (has-ability $struct copy))
             (not (has-ability $struct drop)))))

(= (validate-capability-safety $struct)
   (if (has-ability $struct key)
       (if (has-ability $struct copy)
           (Verdict VIOLATION "Capability struct must not have copy ability")
           (if (has-ability $struct drop)
               (Verdict VIOLATION "Capability struct must not have drop ability")
               (Verdict VALID "Capability struct has key and lacks copy/drop")))
       (Verdict VIOLATION "Capability struct requires key ability")))

(= (is-shared-object-valid $struct)
   (has-ability $struct key))

(= (validate-hot-potato-bijection $issued-count $consumed-count $dangling-count $orphan-count)
   (if (and (== $issued-count $consumed-count)
            (and (== $dangling-count 0)
                 (== $orphan-count 0)))
       (Verdict VALID "Hot-potato receipts satisfy 1:1 linear bijection")
       (Verdict VIOLATION "Hot-potato bijection violated: dangling or orphan receipts")))

;; -----------------------------------------------------------------------------
;; 4. Multi-LLM Context Hygiene
;; Segregates unproven hypotheses from verified ground truth facts.
;; Prohibits feeding unverified HYPOTHESIZED statements as CONFIRMED AST facts
;; to Argon, Flash, or Azure Foundry model-router / gpt-6.2-astra.
;; -----------------------------------------------------------------------------
(: ContextPacket Type)
(: LLMWorker Type)
(: Argon LLMWorker)
(: Flash LLMWorker)
(: FoundryRouter LLMWorker)
(: ModelRouter LLMWorker)
(: Gpt62Astra LLMWorker)

(= (is-verified-ground-truth $claim-status)
   (or (== $claim-status CONFIRMED)
       (== $claim-status EXTRACTED)))

(= (validate-context-hygiene $context-packet $target-worker)
   (if (contains-mixed-unverified-claims $context-packet)
       (if (strict-hygiene-flag $context-packet)
           (Verdict VALID "Hypotheses and Ground Truth strictly segregated with explicit status tagging")
           (Verdict VIOLATION "Context packet conflates unproven hypotheses with confirmed Move ground truth"))
       (Verdict VALID "Pure ground truth packet")))
