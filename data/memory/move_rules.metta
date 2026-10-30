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
;; 3. Key / Store Ability Invariance
;; An object with `key` but NOT `store` cannot be transferred via `public_transfer`.
;; It requires module-internal custom transfer or restricted transfer capability.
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

;; -----------------------------------------------------------------------------
;; 4. Multi-LLM Context Hygiene
;; Segregates unproven hypotheses from verified ground truth facts.
;; Prohibits feeding unverified HYPOTHESIZED statements as CONFIRMED AST facts
;; to Argon, Flash, or Azure Foundry model-router.
;; -----------------------------------------------------------------------------
(: ContextPacket Type)
(: LLMWorker Type)
(: Argon LLMWorker)
(: Flash LLMWorker)
(: FoundryRouter LLMWorker)

(= (is-verified-ground-truth $claim-status)
   (or (== $claim-status CONFIRMED)
       (== $claim-status EXTRACTED)))

(= (validate-context-hygiene $context-packet $target-worker)
   (if (contains-mixed-unverified-claims $context-packet)
       (if (strict-hygiene-flag $context-packet)
           (Verdict VALID "Hypotheses and Ground Truth strictly segregated with explicit status tagging")
           (Verdict VIOLATION "Context packet conflates unproven hypotheses with confirmed Move ground truth"))
       (Verdict VALID "Pure ground truth packet")))
