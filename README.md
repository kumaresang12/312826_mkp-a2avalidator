# A2A Compliance Validator Agent

This repository contains an **Agent-to-Agent (A2A) protocol compliance validator**.  
It validates other agents’ repositories to ensure they adhere to the defined A2A standards.

---

## Features

The validator performs the following checks on a target repository:

1. **README.md Exists**  
   Ensures the repository contains a `README.md` file at any depth.

2. **Agent Card or Profile**  
   Detects `AgentCard` objects or JSON agent profiles.

3. **Agent Capabilities Declared**  
   Verifies that capabilities such as `streaming` or `pushNotifications` are defined.

4. **Skills Declared**  
   Ensures at least one `AgentSkill` is defined with proper metadata.

5. **Input/Output Modalities**  
   Checks that input and output modalities are explicitly declared at the `AgentCard` or `AgentSkill` level.

6. **A2A-Compliant Server**  
   Detects an A2A server implementation:
   - Official SDK servers (e.g., `A2AFastAPIApplication`, `A2AStarletteApplication`)
   - Custom servers exposing:
     - Agent Card endpoint
     - Message send endpoint

7. Server input/output follows **JSON-RPC** protocol:
   - Validates that the input/output follows JSON-RPC 2.0.

8. **Language Agnostic**  
   Supports repositories in any officially supported A2A SDK language:
   - Python, Go, Java, JavaScript, C#

9. **LLM-Based Validation**  
   Uses an Azure OpenAI model to analyze the repository source code and metadata for compliance without executing any code.

---

## Installation

```bash
git clone <this-repo-url>
cd a2a-validator-agent
pip install -r requirements.txt
```
