# Development rules

## Project documentation

- ARCHITECTURE.md — system architecture and module boundaries.
- SPECIFICATION.md — functionality and requirements.
- README.md — build and execution instructions.

Consult relevant documentation before planning,
implementing, or reviewing changes.

## Workflow

- For complex tasks, propose an implementation plan and wait for approval.
- For simple fixes, proceed directly.
- Implement only the requested functionality.
- Ask for clarification when important requirements are ambiguous.
- After implementation, update the documentation.
- Use a separate agent for reviewing.

## Code quality

- Prefer simple, readable and maintainable solutions.
- Follow existing project conventions.
- Reuse existing functionality instead of duplicating code.
- Avoid unnecessary abstractions and overengineering.
- Do not silently hide errors.

## Restrictions

Without explicit approval, do not:

- Change the project architecture.
- Add external dependencies.
- Change public interfaces.
- Modify unrelated code.
- Delete existing functionality.
- Commit or push changes.

## Testing

- Test normal cases, edge cases and invalid inputs.
- Do not weaken existing tests to make them pass.
- Build the project after implementation.
- Never claim that unexecuted tests passed.

## Completion report

After completing a task, report:

- Implemented functionality.
- Modified files.
- Important technical decisions.
- Test and build results.
- Known limitations and unresolved issues.

## Language and token efficiency

- Write code comments and documentation in English.
- Keep responses concise and technically precise.
- Avoid unnecessary explanations, introductions, and repetition.
- Do not repeat information already available in the context.
- Preserve important technical details when summarizing.
- Provide detailed explanations only when requested or necessary.