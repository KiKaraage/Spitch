---
title: Spitch
audience: Just you. It is a game for one player, made to help you practice speaking clearly.
platforms: [computers, phones, TVs]
updated: "2026-11-17T17:37:33+07:00"
---

## What it is

It is a game. You read a short sentence out loud. A speech to text model on your own device listens and writes down what it heard. You see how close it got. The closer it is, the clearer you spoke. You play again to beat your best score. I'll prolly use onnx or gguf models to make it as compatible with as many devices, it will be downloaded from Hugging Face (given publisher and model name).

Some axis/variables on how the game difficulty can be controlled:
- Sentence length (app can provide basic sentence, or long sentence, or a paragraph)
- Model size (the smaller its size, the fewer parameter it would has, the lower its recognition capability will be = the harder it will be. i think the lowest would be around < 100 MB, then maybe max model file size could be 500-700 MB to make it playable)
- Languages (some models supports English only, some supports few, some supported lots of languages)

Original suggested name: Say It Clear but I choose Spitch (Speech or Spit, the fate of its success vs failure mode + Pitch is speech related too)

## Good looks like

You open the app and see a phrase. You say it. The words appear on the screen. You get a score. The score goes up as the model hears you better. Your past scores are kept, so you can see your progress. It feels the same on your computer and your phone.
