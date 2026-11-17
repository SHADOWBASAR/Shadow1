; benchmark generated from python API
(set-info :status unknown)
(declare-fun deposit_mist () Int)
(declare-fun minted_ctokens () Int)
(declare-fun redeemed_mist () Int)
(declare-fun ptb_loops () Int)
(assert
 (>= deposit_mist 100))
(assert
 (<= deposit_mist 100000))
(assert
 (= minted_ctokens deposit_mist))
(assert
 (= redeemed_mist (+ deposit_mist 1)))
(assert
 (= ptb_loops 1024))
(assert
 (let ((?x36 (* (- redeemed_mist deposit_mist) ptb_loops)))
(> ?x36 1000)))
(check-sat)
