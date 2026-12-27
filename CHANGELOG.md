# Changelog

## [0.9.0](https://github.com/Tirso0882/goods/compare/v0.8.0...v0.9.0) (2026-12-27)


### Features

* **agent-core:** end every turn within its budgets, under a lock on the case ([7b99c44](https://github.com/Tirso0882/goods/commit/7b99c4423cb6346e4ec0c629b2e92105dd29f96a))
* **agent:** refuse a second message with "still answering" ([1dac13f](https://github.com/Tirso0882/goods/commit/1dac13f039fe9490d49ff79dda4519cfcf4da46a))


### Bug Fixes

* **backend:** build the admin image with medusa 2.23 ([#267](https://github.com/Tirso0882/goods/issues/267)) ([427e47a](https://github.com/Tirso0882/goods/commit/427e47a1942c7c3e3d29e3a59242fc554abd956f))
* **backend:** build the admin with vite 8 like medusa 2.23 ([5dcdbc2](https://github.com/Tirso0882/goods/commit/5dcdbc2c3e63f4e4e3f969d0e61c924bf81bd692))

## [0.8.0](https://github.com/Tirso0882/goods/compare/v0.7.0...v0.8.0) (2026-11-29)


### Features

* **agent-core:** answer order status with verify_shopper and get_order ([#233](https://github.com/Tirso0882/goods/issues/233)) ([5b04559](https://github.com/Tirso0882/goods/commit/5b0455955ee888bd6ae70c9b4f0d1107ebfe5b02))
* **agent-core:** hand a support case off with a reason and a priority set in code ([#235](https://github.com/Tirso0882/goods/issues/235)) ([88ee4a6](https://github.com/Tirso0882/goods/commit/88ee4a6c082d3a79e1f3d4743b43262655e2a062))
* **agent-core:** trace each turn to langfuse with personal data masked ([#234](https://github.com/Tirso0882/goods/issues/234)) ([8936650](https://github.com/Tirso0882/goods/commit/8936650c7a882d8ce6cc1f0aa7f5515b3ef7a925))
* **compose:** answer chat through litellm on the local model ([#182](https://github.com/Tirso0882/goods/issues/182)) ([6e66b0c](https://github.com/Tirso0882/goods/commit/6e66b0c0df2c11edfe5359ab681ce31610ee363f))
* **sandcastle:** build the sandbox from the project's declarations ([#229](https://github.com/Tirso0882/goods/issues/229)) ([61a3d11](https://github.com/Tirso0882/goods/commit/61a3d11e933009b8efa27898203854d732228d7c)), closes [#210](https://github.com/Tirso0882/goods/issues/210)
* **sandcastle:** give the review addresser CI's failure on a pull request you send back with red CI ([#198](https://github.com/Tirso0882/goods/issues/198)) ([#201](https://github.com/Tirso0882/goods/issues/201)) ([653177f](https://github.com/Tirso0882/goods/commit/653177f156fa2a1994fcfcd627953c92ad899345))
* **sandcastle:** make the factory's prompts generic, and mount the skills the config lists ([#230](https://github.com/Tirso0882/goods/issues/230)) ([a17c334](https://github.com/Tirso0882/goods/commit/a17c334b15b529a45c4b79adecf898148586c793))
* **sandcastle:** read the factory's settings from .factory/factory.config.mts ([#226](https://github.com/Tirso0882/goods/issues/226)) ([53d588b](https://github.com/Tirso0882/goods/commit/53d588bc43ce5662534c0542e07aa2d2988e4bc9)), closes [#208](https://github.com/Tirso0882/goods/issues/208)
* **storefront:** protect the chat route with turnstile and a redis rate limit ([#183](https://github.com/Tirso0882/goods/issues/183)) ([7c12006](https://github.com/Tirso0882/goods/commit/7c12006081b8d5d9bef4bb2eadb7f94b8da3bea2))

## [0.7.0](https://github.com/Tirso0882/goods/compare/v0.6.0...v0.7.0) (2026-11-21)


### Features

* **sandcastle:** address the owner's review on factory pull requests sent back with ready-for-agent ([#197](https://github.com/Tirso0882/goods/issues/197)) ([a1e811b](https://github.com/Tirso0882/goods/commit/a1e811b18aca3de60ba655d7d19ddd0260aa751d))
* **sandcastle:** bring conflicting factory pull requests up to date with main ([#189](https://github.com/Tirso0882/goods/issues/189)) ([14049c5](https://github.com/Tirso0882/goods/commit/14049c53f5de7c2eaf552d4eeb7b062e5eeaf4e7))
* **sandcastle:** build ready-for-agent tickets into pull requests ([29f218d](https://github.com/Tirso0882/goods/commit/29f218de98482f12517d63c0381cdb656f38251a))
* **sandcastle:** fail the environment check when a host secret or a canary reaches the sandbox ([#192](https://github.com/Tirso0882/goods/issues/192)) ([9510659](https://github.com/Tirso0882/goods/commit/9510659ad383f2eb3ca7b54a150d6a37c00ae274))
* **sandcastle:** read agents' answers as structured output ([#190](https://github.com/Tirso0882/goods/issues/190)) ([e39e020](https://github.com/Tirso0882/goods/commit/e39e02039508369a8bfbd21d1ce105f3a101b012))


### Bug Fixes

* **sandcastle:** don't cut an agent's answer short, and take a null test in the review ([#190](https://github.com/Tirso0882/goods/issues/190)) ([5e3b90c](https://github.com/Tirso0882/goods/commit/5e3b90cac83cda64843788744ff2d8a1a2c90eb2))
* **sandcastle:** match the repo .env's keys by name only when they look like secrets, so a port in the sandbox doesn't fail the check ([#192](https://github.com/Tirso0882/goods/issues/192)) ([5b51618](https://github.com/Tirso0882/goods/commit/5b51618350882fe6a3cc58e60ab5d8ab2e8e1679))
* **sandcastle:** run the environment check from the repo root, so its sandbox gets .sandcastle/.env as an agent's does ([#192](https://github.com/Tirso0882/goods/issues/192)) ([c821b0e](https://github.com/Tirso0882/goods/commit/c821b0e1c04ddd17b0c43ae181767b42d8dd12ec))
* **sandcastle:** stop a ticket when its sandbox setup fails ([7680212](https://github.com/Tirso0882/goods/commit/7680212e77cd16fee1ba37c90fd06713bcad9a85))

## [0.6.0](https://github.com/Tirso0882/goods/compare/v0.5.0...v0.6.0) (2026-11-18)


### Features

* **agent-core:** retry a turn without storing the shopper's message twice ([#160](https://github.com/Tirso0882/goods/issues/160)) ([83781fd](https://github.com/Tirso0882/goods/commit/83781fdd96b0adf2279baccc23bc7f034e3ef094))
* **agent:** answer a failed turn with its case and take a retry flag ([#160](https://github.com/Tirso0882/goods/issues/160)) ([1b7d9cb](https://github.com/Tirso0882/goods/commit/1b7d9cba0138b564b3d9e89b02f18a897c757ebe))
* **storefront:** show the chat's working, retry and error states ([#160](https://github.com/Tirso0882/goods/issues/160)) ([b385a5a](https://github.com/Tirso0882/goods/commit/b385a5a9a70054b2d57118bc71d1ddd5240a324f))


### Bug Fixes

* **storefront:** refresh the region list every 60 seconds ([accb38b](https://github.com/Tirso0882/goods/commit/accb38ba960da4ca62d718d299cb601e75134f24))

## [0.5.0](https://github.com/Tirso0882/goods/compare/v0.4.0...v0.5.0) (2026-11-15)


### Features

* **backend:** get one order through the commerce port ([#152](https://github.com/Tirso0882/goods/issues/152)) ([5342dd1](https://github.com/Tirso0882/goods/commit/5342dd16cca538bbc5726a4adb6a5fbebeb95fd7))
* **backend:** verify a guest shopper through the support route ([#151](https://github.com/Tirso0882/goods/issues/151)) ([2d673c0](https://github.com/Tirso0882/goods/commit/2d673c0f75c2faaec1bd769b247d42a71663956b))
* **compose:** pass the agent support secret to the backend ([#151](https://github.com/Tirso0882/goods/issues/151)) ([3b3a549](https://github.com/Tirso0882/goods/commit/3b3a5492072169cb1123ad8410ee409512407bdb))
* **contracts:** add the commerce port contract with verify and get-order ([#151](https://github.com/Tirso0882/goods/issues/151)) ([e2c5d64](https://github.com/Tirso0882/goods/commit/e2c5d64df01025a29f8925f37a4b601c84d0e86b))
* **seed:** give every seeded parcel a tracking number ([#152](https://github.com/Tirso0882/goods/issues/152)) ([ff9f232](https://github.com/Tirso0882/goods/commit/ff9f23280fa31897eccd7ed0b804be7faf0800c9))

## [0.4.0](https://github.com/Tirso0882/goods/compare/v0.3.0...v0.4.0) (2026-11-14)


### Features

* **agent:** add the Python workspace and the agent service shell ([#150](https://github.com/Tirso0882/goods/issues/150)) ([87d42b9](https://github.com/Tirso0882/goods/commit/87d42b96691d2eba5d39d32180271442aed3618d))
* **compose:** create the agent and LiteLLM databases and run the agent ([#150](https://github.com/Tirso0882/goods/issues/150)) ([51b9071](https://github.com/Tirso0882/goods/commit/51b9071bc6c949df65aaccd636057cba5a66b8c6))

## [0.3.0](https://github.com/Tirso0882/goods/compare/v0.2.2...v0.3.0) (2026-11-08)


### Features

* **scripts:** add pnpm day for the daily local workflow ([96197dd](https://github.com/Tirso0882/goods/commit/96197dd8f05438d2b36cbe35529aae0dc088a9c5))
* **scripts:** make pnpm day stop also stop pnpm dev and stripe listen ([00b7dcd](https://github.com/Tirso0882/goods/commit/00b7dcd9470d2028ab150e20695abe4dbc93c72d))

## [0.2.2](https://github.com/Tirso0882/goods/compare/v0.2.1...v0.2.2) (2026-11-08)


### Bug Fixes

* **docker:** let the backend deploy step fetch tarballs missing from the store ([58911ff](https://github.com/Tirso0882/goods/commit/58911ff955f5ff629e5e54b3697fe9d7923adbef))

## [0.2.1](https://github.com/Tirso0882/goods/compare/v0.2.0...v0.2.1) (2026-11-08)


### Bug Fixes

* **seed:** remove claims the catalog's fields don't back ([#133](https://github.com/Tirso0882/goods/issues/133)) ([5b9a331](https://github.com/Tirso0882/goods/commit/5b9a331cfa3b20165ed694a11d4dfb413d725572))

## [0.2.0](https://github.com/Tirso0882/goods/compare/v0.1.2...v0.2.0) (2026-10-27)


### Features

* **backup:** nightly encrypted backups and a restore drill ([#19](https://github.com/Tirso0882/goods/issues/19)) ([c2a0084](https://github.com/Tirso0882/goods/commit/c2a0084b97b2eb9235a0fe3b5bc051f8008e7696))
* **backup:** nightly encrypted backups of every database, media and Railway config ([#19](https://github.com/Tirso0882/goods/issues/19)) ([3d66bc5](https://github.com/Tirso0882/goods/commit/3d66bc523a430a21ed5acf7fa53e4b183d957946))
* **backup:** report every run to a Better Stack heartbeat ([#19](https://github.com/Tirso0882/goods/issues/19)) ([950c7de](https://github.com/Tirso0882/goods/commit/950c7dec007d4da6820c2f7c93e65bcd36aee3f4))

## [0.1.2](https://github.com/Tirso0882/goods/compare/v0.1.1...v0.1.2) (2026-10-26)


### Bug Fixes

* **storefront:** revert the rollback drill ([#66](https://github.com/Tirso0882/goods/issues/66)) ([#85](https://github.com/Tirso0882/goods/issues/85)) ([24a6b33](https://github.com/Tirso0882/goods/commit/24a6b33312f751a4b90c21196001eaa6325d69d4))

## [0.1.1](https://github.com/Tirso0882/goods/compare/v0.1.0...v0.1.1) (2026-10-26)


### Bug Fixes

* **storefront:** break the category page for the rollback drill ([#66](https://github.com/Tirso0882/goods/issues/66)) ([1c37d39](https://github.com/Tirso0882/goods/commit/1c37d39224ea3b0ef073def7d86539888fdccd58))
* **storefront:** break the category page for the rollback drill ([#66](https://github.com/Tirso0882/goods/issues/66)) ([2a6fd73](https://github.com/Tirso0882/goods/commit/2a6fd73d365c7ad7831f8e1409ca6494195be829))

## 0.1.0 (2026-10-26)


### Features

* **payments:** Stripe test checkout through Medusa's Stripe provider ([#8](https://github.com/Tirso0882/goods/issues/8)) ([#29](https://github.com/Tirso0882/goods/issues/29)) ([4b8764b](https://github.com/Tirso0882/goods/commit/4b8764bfbf24e234e62e9afe83ef8d7842364ee4))
* **seed:** synthetic customers and orders in every support state ([#7](https://github.com/Tirso0882/goods/issues/7)) ([#28](https://github.com/Tirso0882/goods/issues/28)) ([d5dd13a](https://github.com/Tirso0882/goods/commit/d5dd13a19c60c6881f36bbc3092afa8080dc6719))


### Bug Fixes

* **ci:** pass RAILWAY_TOKEN to the deploy workflow ([#17](https://github.com/Tirso0882/goods/issues/17)) ([71c1171](https://github.com/Tirso0882/goods/commit/71c117160729e3913d7384fda4490103151360a9))
* **deps:** bump next to 15.5.27 for GHSA-4jqv-mc3x-m676 and GHSA-mcj8-r9mp-w47p ([#50](https://github.com/Tirso0882/goods/issues/50)) ([e4e3e9c](https://github.com/Tirso0882/goods/commit/e4e3e9c416d7b5abfc188de31f76e322c71082a0))
* **search:** reindex products when a shared option or option value changes ([#25](https://github.com/Tirso0882/goods/issues/25)) ([8cab4a9](https://github.com/Tirso0882/goods/commit/8cab4a99c5803e3dbd42ec05db3f4d0e983b96c3))
* **seed:** stop creating starter clothing products instead of deleting them ([#26](https://github.com/Tirso0882/goods/issues/26)) ([e791b3a](https://github.com/Tirso0882/goods/commit/e791b3a0cca877cc7f10b284dd041e683b5565e6))
