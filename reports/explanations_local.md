# Explications individuelles — german-credit, modèle v12

Seuil de refus : P(bad) >= 0.318.

## refus_net — demande 230 : P(bad) = 0.876 → REFUS

Principaux motifs défavorables :

- checking_status = <0 (+0.63)
- other_payment_plans = bank (+0.52)
- property_magnitude = no known property (+0.37)

Principaux éléments favorables :

- personal_status = male single (-0.19) [attribut sensible]
- housing = for free (-0.04)
- existing_credits = 1 (-0.04)

Test contrefactuel (un seul attribut sensible modifié) : aucun.

![waterfall](shap_waterfall_refus_net.png)

## acceptation_nette — demande 160 : P(bad) = 0.031 → ACCORD

Principaux motifs défavorables :

- num_dependents = 2 (+0.18)
- own_telephone = none (+0.12)
- existing_credits = 2 (+0.07)

Principaux éléments favorables :

- checking_status = no checking (-0.68)
- installment_commitment = 1 (-0.54)
- savings_status = no known savings (-0.53)

Test contrefactuel (un seul attribut sensible modifié) : aucun.

![waterfall](shap_waterfall_acceptation_nette.png)

## cas_limite — demande 283 : P(bad) = 0.318 → REFUS

Principaux motifs défavorables :

- other_payment_plans = bank (+0.52)
- credit_history = all paid (+0.31)
- installment_commitment = 4 (+0.25)

Principaux éléments favorables :

- savings_status = no known savings (-0.53)
- employment = 4<=X<7 (-0.35)
- purpose = radio/tv (-0.25)

Test contrefactuel (un seul attribut sensible modifié) : foreign_worker -> no.

![waterfall](shap_waterfall_cas_limite.png)

