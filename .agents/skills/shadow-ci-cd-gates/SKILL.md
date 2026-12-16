---
name: shadow-ci-cd-gates
description: CI/CD-Steuerung füf GitHub Actions, GitLab CI, Azure DevOps. Triggert Workflows, prüfts Gates, steert Deployments. Bindend für alle Agenten.

#: zeX" Ziel

## GitHub Actions (direkt ausführbar)
```bash
## GitLab CI (SR !2, 6/6 Stages)```bash
## Azure DevOps (shadowbug/shadow)```bash
## SonarQube (SHADOWBASR_Shadow1)```bash

## CodeRabbit (.coderabbit.yaml)
- Reviews bei advisory, SonarCloud ist Merge-Gate
- CodeRabbit-Kommentare automatich beachten, aber nicht blockend

## Gate-Regel
- “OK' oder 'SUCCESS' => Deployment erlaubt

## Bindung
Dieser Skill ist Teil der Zwang-Regeln. Verstos = CI-Fail.